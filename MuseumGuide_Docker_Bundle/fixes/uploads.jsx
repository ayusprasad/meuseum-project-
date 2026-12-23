import {r as React} from './index-EerCaxE5.js'
import {SimpleTable,dateLabel} from './desk.js'
import {Picture} from './gallery.js'

// The analytics feed includes historical submissions. Only the folder view can change a document.
export function Uploads({items}){
  return <SimpleTable caption="Upload history" items={items} columns={[
    ['filename','Document',(value,row)=><div className="du-file"><Picture src={row.image_url} loading="lazy"/>{value}</div>],
    ['uploader','Uploaded by'],['created_at','Uploaded',value=>dateLabel(value)],['status','Status'],['reason','Details']
  ]}/>
}
