// Same-origin client. The host app supplies its existing cookie/CSRF-aware request function.
type Http = (url:string, init?:RequestInit) => Promise<Response>
export interface Artifact {
  id:string; folder_id:string; artifact_no:string; name:string; image_url:string|null
  details:Record<string,unknown>; summary:string; two_line_summary:string; suggested_questions:string[]
  description_verified:boolean
  warmed:boolean; source:string; uploaded_at:number|null
  confidence:string|number|null
}
export interface Folder {
  folder_id:string; folder_name:string; display_name:string; description:string
  document_count:number; image_url:string|null
}
export interface FolderDocument {
  folder_id:string; folder_name:string; doc_id:string; original_filename:string; stored_filename:string
  status:'pending'|'approved'|'rejected'; index_status:'queued'|'processing'|'indexed'|'failed'|null
  uploaded_by:string; approved_by:string|null; created_at:string; updated_at:string
  page_count:number|null; image_url:string|null; error:string|null; rejection_reason:string|null
}
export interface SourcePage {folder_id:string;doc_id:string;page:number;title:string;text:string}
type Chat = {artifact_id:string; folder_id:string; question:string; history?:{role:'user'|'assistant';text:string}[]
  session_id?:string; allow_web?:boolean; language?:string; input_mode?:string}
export type ChatResult = {
  answer:string
  verified:boolean
  partial?:boolean
  blocks?:{text:string;refs:number[]}[]
  source_heading?:string
  citations:{doc_id:string;doc_name:string;page:number;text:string}[]
  supported_facets:string[]
  not_found_facets:string[]
  validation:{crag_grade:'Correct'|'Partial'|'Incorrect';claim_checks:unknown[];hallucination_check:'Passed'|'Failed'|'Not applicable'}
  audio_ready:boolean
}
type Report = {status:'PASS'|'FAIL';stages:Record<string,{status:'PASS'|'FAIL';ms:number}>}
type Payload = {payload:string;source?:'camera'|'link'}
const recordPath=(id:string)=>'/api/artifacts/'+encodeURIComponent(id)
export const foldersPath='/api/folders'
export const folderPath=(id:string)=>foldersPath+'/'+encodeURIComponent(id)
export const documentsPath=(id:string)=>folderPath(id)+'/documents'
export const documentPath=(folder:string,doc:string)=>documentsPath(folder)+'/'+encodeURIComponent(doc)
const post=(body:unknown,signal:AbortSignal):RequestInit=>({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal})
async function typed<T>(response:Response):Promise<T>{
  if(!response.ok)throw Error('Museum request failed ('+response.status+')')
  return response.json()
}
export const museumApi={
  async scan(http:Http,body:Payload,signal:AbortSignal){
    const response=await http('/api/scan',post(body,signal))
    if(!response.ok)return {status:response.status}
    const record=await typed<Artifact>(response)
    if(!record.folder_id || record.folder_id!==record.id)throw Error('Mismatched folder')
    return {status:response.status,record}
  },
  async artifact(id:string,fromScan:boolean,signal:AbortSignal){
    return fetch(recordPath(id)+(fromScan?'?via=scan':''),{signal,cache:'no-store'})
  },
  async source(id:string,docId:string,page:number,signal:AbortSignal){
    const path=documentPath(id,docId)+'/source?page='+page
    const data=await typed<SourcePage>(await fetch(path,{signal,cache:'no-store'}))
    if(data.folder_id!==id||data.doc_id!==docId||data.page!==page)throw Error('Mismatched page')
    return data
  },
  health:(http:Http,signal:AbortSignal)=>http('/api/health',{cache:'no-store',signal}),
  async check(signal:AbortSignal){
    return (await typed<{scan_to_chat:Report}>(await fetch('/api/diagnostics',{cache:'no-store',signal}))).scan_to_chat
  },
  async chat(http:Http,body:Chat,signal:AbortSignal):Promise<Response>{
    // Retry once before a response is received. Mid-stream replay would duplicate
    // tokens and analytics, so the consumer offers an explicit retry instead.
    for(let attempt=0; ;attempt++){
      signal.throwIfAborted()
      try{
        const response=await http('/api/chat',post(body,signal))
        if(attempt || ![502,503,504].includes(response.status))return response
        await response.body?.cancel()
      }catch(error){if(signal.aborted||attempt||!(error instanceof TypeError))throw error}
      await new Promise(resolve=>setTimeout(resolve,600))
    }
  }
}
