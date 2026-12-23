import {r as React,L as Link,c as useLocation} from "./index-EerCaxE5.js"
import {StaffOnly,Glyph,AddDocument,Refresh} from "./desk.js"
import {Folders} from "./folders.js"

export default function CuratorPage(){return <StaffOnly component={Curator}/>}
function Curator({identity,request}){
  const manager=identity.role==='MANAGER'
  const [revision,reload]=React.useReducer(n=>n+1,0)
  const folderId=new URLSearchParams(useLocation().search).get('folder')
  return <div className="desk">
    <div className="ds-curator ds-stack">
      {manager&&<Link className="ds-back" to="/manager?section=documents"><Glyph name="left" size={17}/>Manager dashboard</Link>}
      <div className="ds-heading">
        <div>
          <h1>Folders</h1>
          <p className="ds-muted">Each artifact has one folder and one QR code for all its approved documents.</p>
        </div>
        <div className="ds-actions"><Refresh onClick={reload}/><AddDocument folderId={folderId}/></div>
      </div>
      <Folders manager={manager} request={request} revision={revision} reload={reload}/>
    </div>
  </div>
}
