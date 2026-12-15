// Same-origin client. The host app supplies its existing cookie/CSRF-aware request function.
type Http = (url:string, init?:RequestInit) => Promise<Response>
export interface DocumentRef {pdf:string|null; title:string; pages:number[]; view_url:string|null}
export interface Artifact {
  id:string; artifact_id:string; artifact_no:string; name:string; image_url:string; qr_url:string
  details:Record<string,unknown>; summary:string; two_line_summary:string; suggested_questions:string[]
  documents:DocumentRef[]; warmed:boolean; source:string; uploaded_at:number|null
  confidence:string|number|null; pdf_url:string|null; transcript_url:string|null
}
export interface SourcePage {artifact_id:string;page:number;title:string;text:string;pdf_url:string|null}
type Chat = {artifact_id:string; question:string; history?:{role:'user'|'assistant';text:string}[]
  session_id?:string; allow_web?:boolean; language?:string; input_mode?:string}
type Report = {status:'PASS'|'FAIL';stages:Record<string,{status:'PASS'|'FAIL';ms:number}>}
type Payload = {payload:string;source?:'camera'|'paste'|'upload'|'link'}
const recordPath=(id:string)=>'/api/artifacts/'+encodeURIComponent(id)
let scanned:{record:Artifact; at:number}|undefined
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
    if(!record.artifact_id || record.artifact_id!==record.id)throw Error('Mismatched record')
    if(!signal.aborted)scanned={record,at:Date.now()}
    return {status:response.status,record}
  },
  async artifact(id:string,fromScan:boolean,signal:AbortSignal){
    const entry=scanned
    if(fromScan && entry?.record.id===id && Date.now()-entry.at<5000)
      return Response.json(entry.record)
    return fetch(recordPath(id)+(fromScan?'?via=scan':''),{signal})
  },
  async source(id:string,page:number,signal:AbortSignal){
    const data=await typed<SourcePage>(await fetch(recordPath(id)+'/source?page='+page,{signal}))
    if(data.artifact_id!==id||data.page!==page)throw Error('Mismatched page')
    return data
  },
  decode:(http:Http,form:FormData,signal:AbortSignal)=>http('/api/decode-qr',{method:'POST',body:form,signal}),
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
