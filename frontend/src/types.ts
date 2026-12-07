export interface FlightLeg {
  airlineCode: string
  departure: string
  arrival: string
  duration: string
  duration_minutes: number
  stops: string
  stopCount: number
  stopAirports: string[]
}

export interface FlightOption {
  id: string
  price: number
  tripType: string
  legs: FlightLeg[]
  bookingUrl?: string
}

export interface BookingUrlRequest {
  session_id: string
  result_set_id: string
  flight_id: string
}

export interface BookingUrlResponse {
  bookingUrl: string
}

export interface ChatRequest {
  workspace?: {workspace_key:string}
  message: string
  session_id?: string
  context?: {
    timeZone?: string
    location?: string
    filters?: FilterTag[]
    profile_defaults?: string
  }
}

export interface FilterTag {
  id: string
  label: string
}

export interface Hotel { name:string; price:number; currency:string; stars:number|null; rating:number|null; url:string }
interface Sight {name:string; url:string; map:string}
export interface SightResults {
  place:string; total:number; as_of?:string; source?:string; note:string
  official:(Sight & {region:string; year:string})[]
  extra?:Sight[]
  nearby:Sight[]
}
export interface FinalAnswer { summary:string; columns:string[]; rows:string[][]; notes:string[] }
export interface Itinerary { final_answer?:FinalAnswer|null; questions?:string[]; choices?:string[]; attractions?:SightResults|null; overview:string; itinerary:string[]; hotel_summary:string; hotels:Hotel[] }
export interface ChatResponse extends Itinerary {
  execution_status?:string
  reply: string
  flights: FlightOption[] | null
  resultSetId?: string | null
  description_of_recommendation?: string | null
  intent?: Record<string, unknown>
}

export type ChatProgressStage =
  | 'starting_pipeline'
  | 'checking_intent'
  | 'extracting_query'
  | 'extracting_preferences'
  | 'searching_flights'
  | 'ranking_results'
  | 'preparing_results'
  | 'writing_recommendation'

export interface ChatProgressEvent {
  type: 'progress'
  stage: ChatProgressStage
  message: string
}
