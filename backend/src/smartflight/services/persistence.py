"""MySQL is the source of truth for profiles, conversations and durable tasks."""
import json
import os
from uuid import uuid4

import pymysql
from fastapi import HTTPException
from smartflight.config import settings


def connect():
    return pymysql.connect(host=os.environ['SMARTFLIGHT_MYSQL_HOST'],
        port=int(os.environ['SMARTFLIGHT_MYSQL_PORT']), user=os.environ['SMARTFLIGHT_MYSQL_USER'],
        password=os.environ['SMARTFLIGHT_MYSQL_PASSWORD'], database=os.environ['SMARTFLIGHT_MYSQL_DATABASE'],
        charset='utf8mb4', autocommit=False, connect_timeout=5,
        cursorclass=pymysql.cursors.DictCursor)


def initialize():
    statements = [
        '''CREATE TABLE IF NOT EXISTS app_profiles (
            id CHAR(36) PRIMARY KEY, owner CHAR(36) NOT NULL, name VARCHAR(32) NOT NULL,
            data JSON NOT NULL, revision INT NOT NULL DEFAULT 1, deleted BOOLEAN NOT NULL DEFAULT FALSE,
            UNIQUE KEY profile_name(owner,name)) ENGINE=InnoDB''',
        '''CREATE TABLE IF NOT EXISTS app_sessions (
            id CHAR(36) PRIMARY KEY, owner CHAR(36) NOT NULL, profile_id CHAR(36),
            defaults JSON, use_defaults BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMP(6) DEFAULT CURRENT_TIMESTAMP(6), INDEX(owner,profile_id)) ENGINE=InnoDB''',
        '''CREATE TABLE IF NOT EXISTS app_turns (
            id CHAR(36) PRIMARY KEY, session_id CHAR(36) NOT NULL, request JSON NOT NULL,
            status VARCHAR(20) NOT NULL, response JSON, error TEXT,
            created_at TIMESTAMP(6) DEFAULT CURRENT_TIMESTAMP(6),
            updated_at TIMESTAMP(6) DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
            INDEX(session_id,created_at)) ENGINE=InnoDB''',
        '''CREATE TABLE IF NOT EXISTS app_events (
            id BIGINT AUTO_INCREMENT PRIMARY KEY, turn_id CHAR(36) NOT NULL, data JSON NOT NULL,
            INDEX(turn_id,id)) ENGINE=InnoDB''',
        '''CREATE TABLE IF NOT EXISTS app_state (
            session_id VARCHAR(100) NOT NULL, namespace VARCHAR(40) NOT NULL,
            data JSON NOT NULL, PRIMARY KEY(session_id,namespace)) ENGINE=InnoDB''',
    ]
    with connect() as conn, conn.cursor() as cur:
        for statement in statements: cur.execute(statement)
        cur.execute("UPDATE app_turns SET status='interrupted', error='服务重启中断了任务；已保存输入和执行记录，可手动重试。' WHERE status='running'")
        conn.commit()


def state_get(session_id, namespace, default=None):
    with connect() as conn, conn.cursor() as cur:
        cur.execute('SELECT data FROM app_state WHERE session_id=%s AND namespace=%s',(session_id,namespace))
        row=cur.fetchone()
    return json.loads(row['data']) if row else default


def state_put(session_id, namespace, data):
    with connect() as conn, conn.cursor() as cur:
        cur.execute('INSERT INTO app_state VALUES (%s,%s,%s) ON DUPLICATE KEY UPDATE data=VALUES(data)',
                    (session_id,namespace,json.dumps(data,ensure_ascii=False,default=str)))
        conn.commit()


def profiles(owner):
    with connect() as conn, conn.cursor() as cur:
        cur.execute('SELECT id,data,revision FROM app_profiles WHERE owner=%s AND deleted=FALSE ORDER BY name',(owner,))
        return [dict(json.loads(row['data']),id=row['id'],revision=row['revision']) for row in cur.fetchall()]


def save_profile(owner, profile, importing=False):
    data=profile.model_dump(mode='json'); pid=data['id'] or str(uuid4())
    with connect() as conn, conn.cursor() as cur:
        cur.execute('SELECT owner,revision,deleted FROM app_profiles WHERE id=%s FOR UPDATE',(pid,))
        old=cur.fetchone()
        if old and old['owner']!=owner: raise HTTPException(404,'用户不存在。')
        if old and importing: return pid
        if old and (old['deleted'] or old['revision']!=data['revision']):
            raise HTTPException(409,'档案已经变化，请重新打开后编辑。')
        try:
            if old:
                cur.execute('UPDATE app_profiles SET name=%s,data=%s,revision=revision+1 WHERE id=%s',
                            (data['name'],json.dumps(data,ensure_ascii=False),pid))
            else:
                cur.execute('INSERT INTO app_profiles(id,owner,name,data) VALUES (%s,%s,%s,%s)',
                            (pid,owner,data['name'],json.dumps(data,ensure_ascii=False)))
            conn.commit()
        except pymysql.IntegrityError as exc:
            raise HTTPException(409,'已有同名用户，请换一个昵称。') from exc
    return pid


def delete_profile(owner, pid, revision):
    with connect() as conn, conn.cursor() as cur:
        cur.execute('UPDATE app_profiles SET deleted=TRUE,revision=revision+1 WHERE owner=%s AND id=%s AND revision=%s AND deleted=FALSE',
                    (owner,pid,revision))
        if cur.rowcount!=1: raise HTTPException(409,'档案已变化，请刷新。')
        conn.commit()


def new_session(owner, profile_id=None):
    profile=next((p for p in profiles(owner) if p['id']==profile_id),None)
    if profile_id and not profile: raise HTTPException(404,'用户不存在。')
    sid=str(uuid4())
    with connect() as conn, conn.cursor() as cur:
        cur.execute('INSERT INTO app_sessions(id,owner,profile_id,defaults) VALUES (%s,%s,%s,%s)',
                    (sid,owner,profile_id,json.dumps(profile,ensure_ascii=False)))
        conn.commit()
    return sid


def session(owner, sid):
    with connect() as conn, conn.cursor() as cur:
        cur.execute('SELECT * FROM app_sessions WHERE owner=%s AND id=%s',(owner,sid))
        row=cur.fetchone()
        if not row: raise HTTPException(404,'会话不存在。')
        if row['profile_id']:
            cur.execute('SELECT deleted FROM app_profiles WHERE id=%s',(row['profile_id'],))
            profile=cur.fetchone()
            if not profile or profile['deleted']: raise HTTPException(404,'用户已删除。')
        row['defaults']=json.loads(row['defaults']) if row['defaults'] else None
        cur.execute('SELECT id FROM app_turns WHERE session_id=%s ORDER BY created_at,id',(sid,))
        row['turns']=[turn(owner,t['id']) for t in cur.fetchall()]
    return row


def sessions(owner, profile_id):
    with connect() as conn, conn.cursor() as cur:
        cur.execute('SELECT id,created_at FROM app_sessions WHERE owner=%s AND profile_id <=> %s ORDER BY created_at DESC LIMIT 50',(owner,profile_id))
        return cur.fetchall()


def create_turn(owner, payload, use_defaults):
    sid=payload['session_id']; session(owner,sid)
    tid=str(uuid4())
    with connect() as conn, conn.cursor() as cur:
        cur.execute('SELECT defaults,use_defaults FROM app_sessions WHERE id=%s FOR UPDATE',(sid,))
        row=cur.fetchone()
        cur.execute("SELECT COUNT(*) AS n FROM app_turns WHERE session_id=%s AND status='running'",(sid,))
        if cur.fetchone()['n']: raise HTTPException(409,'本会话已有任务正在运行。')
        cur.execute('SELECT COUNT(*) AS n FROM app_turns WHERE session_id=%s',(sid,))
        if not cur.fetchone()['n']:
            cur.execute('UPDATE app_sessions SET use_defaults=%s WHERE id=%s',(use_defaults,sid))
        else: use_defaults=bool(row['use_defaults'])
        payload['context']=dict(payload.get('context') or {},profile_defaults=json.loads(row['defaults']) if use_defaults else None)
        cur.execute('INSERT INTO app_turns(id,session_id,request,status) VALUES (%s,%s,%s,%s)',
                    (tid,sid,json.dumps(payload,ensure_ascii=False),'running'))
        conn.commit()
    return tid,payload


def turn(owner, tid):
    with connect() as conn, conn.cursor() as cur:
        cur.execute('SELECT t.* FROM app_turns t JOIN app_sessions s ON s.id=t.session_id WHERE t.id=%s AND s.owner=%s',(tid,owner))
        row=cur.fetchone()
        if not row: raise HTTPException(404,'任务不存在。')
        for key in ('request','response'): row[key]=json.loads(row[key]) if row[key] else None
        cur.execute('SELECT data FROM app_events WHERE turn_id=%s ORDER BY id',(tid,))
        row['events']=[json.loads(event['data']) for event in cur.fetchall()]
    return row


def event(tid, data):
    with connect() as conn, conn.cursor() as cur:
        cur.execute('INSERT INTO app_events(turn_id,data) VALUES (%s,%s)',(tid,json.dumps(data,ensure_ascii=False,default=str)))
        conn.commit()


def finish(tid, status, response=None, error=None):
    with connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE app_turns SET status=%s,response=%s,error=%s WHERE id=%s AND status='running'",
                    (status,json.dumps(response,ensure_ascii=False,default=str) if response else None,error,tid))
        conn.commit()
