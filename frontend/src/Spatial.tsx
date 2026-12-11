import {useEffect,useState,type RefObject} from 'react'

type Pair=[number,number]
type Player={id:string,team:string,image:Pair,pitch:Pair|null}
type Shape={players:number,width_m:number,depth_m:number,nearest_m:number}
type Row={index:number,time:number,shot:number,players:Player[],dimensions:Pair|null,calibration:number|null,metrics:Record<string,Shape>|null}
type Frame={id:string,seconds:number}
type Saved={start:number,end:number,check_errors_m:number[]}
type Mark={image:Pair,x:string,y:string}
const colour=(team:string)=>team==='A'?'#bde879':team==='B'?'#78b9f4':'#bec4c1'

function rowAt(rows:Row[],time:number){
  let lo=0,hi=rows.length
  while(lo<hi){const mid=(lo+hi)>>>1;if(rows[mid].time<=time+.000001)lo=mid+1;else hi=mid}
  return lo-1
}
async function checked(url:string,options?:RequestInit){
  const res=await fetch(url,options)
  if(!res.ok){const e=await res.json().catch(()=>({}));throw Error(typeof e.detail==='string'?e.detail:'Invalid calibration or unavailable tracking data.')}
  return res
}

function Editor({base,frames,refresh}:{base:string,frames:Frame[],refresh:()=>void}){
  const [anchor,setAnchor]=useState(frames[0]?.id??''),[marks,setMarks]=useState<Mark[]>([])
  const [length,setLength]=useState(''),[width,setWidth]=useState(''),[busy,setBusy]=useState(false),[message,setMessage]=useState('')
  const [saved,setSaved]=useState<Saved[]>([])
  async function list(){setSaved(await (await checked(base+'/calibrations')).json())}
  useEffect(()=>{list().catch(e=>setMessage(String(e)))},[base])
  async function save(){
    setBusy(true);setMessage('')
    try{
      const points=marks.map(m=>({image:m.image,pitch:[Number(m.x),Number(m.y)]}))
      const result:Saved=await (await checked(base+'/calibrations',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({frame_id:anchor,length:Number(length),width:Number(width),fit:points.slice(0,-2),check:points.slice(-2)})})).json()
      await list();refresh();setMessage('Validated frames '+result.start+'–'+result.end+'. Maximum check error '+Math.max(...result.check_errors_m).toFixed(2)+' m.')
    }catch(e){setMessage(String(e))}finally{setBusy(false)}
  }
  return <details><summary>Calibrate pitch landmarks</summary><p>Choose a source frame. Enter the known pitch dimensions. Click four or more landmarks around the area of play, then two independent check points. Enter their measured pitch coordinates from the same corner, with x along the length.</p>
    <label>Source frame <select value={anchor} onChange={e=>{setAnchor(e.target.value);setMarks([]);setMessage('')}}>{frames.map(f=><option key={f.id} value={f.id}>{f.id} · {f.seconds.toFixed(2)} s</option>)}</select></label>
    <div className="landmarks">{anchor&&<img src={base+'/frames/'+anchor} alt="Select measured pitch landmarks on this source frame" onClick={e=>{if(marks.length>=22)return;const r=e.currentTarget.getBoundingClientRect();setMarks([...marks,{image:[(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height],x:'',y:''}])}}/>}{marks.map((m,i)=><span key={i} style={{left:m.image[0]*100+'%',top:m.image[1]*100+'%'}}>{i+1}</span>)}</div>
    <div className="sp-inputs"><label>Pitch length (m)<input type="number" min={90} max={120} value={length} onChange={e=>setLength(e.target.value)}/></label><label>Pitch width (m)<input type="number" min={45} max={90} value={width} onChange={e=>setWidth(e.target.value)}/></label></div>
    {marks.map((m,i)=><div key={i} className="sp-inputs"><strong>{i+1} · {marks.length>=6&&i>=marks.length-2?'Check':'Fit'}</strong>{(['x','y'] as const).map(k=><label key={k}>{k} (m)<input type="number" step="any" value={m[k]} onChange={e=>setMarks(marks.map((v,j)=>j===i?{...v,[k]:e.target.value}:v))}/></label>)}</div>)}
    <button className="quiet" disabled={!marks.length||busy} onClick={()=>setMarks(marks.slice(0,-1))}>Undo landmark</button>
    <button className="primary" disabled={busy||!length||!width||marks.length<6||marks.some(m=>m.x===''||m.y==='')} onClick={save}>{busy?'Checking camera stability…':'Validate calibration'}</button>
    <p role="status">{message}</p>{saved.map(s=><div key={s.start}>Frames {s.start}–{s.end} <button className="quiet" onClick={async()=>{try{await checked(base+'/calibrations/'+s.start,{method:'DELETE'});await list();refresh()}catch(e){setMessage(String(e))}}}>Remove calibration</button></div>)}
  </details>
}

export default function Spatial({base,frames,video}:{base:string,frames:Frame[],video:RefObject<HTMLVideoElement|null>}){
  const [rows,setRows]=useState<Row[]>([]),[time,setTime]=useState(0),[revision,setRevision]=useState(0),[error,setError]=useState('')
  const [heat,setHeat]=useState(false),[trails,setTrails]=useState(true),[team,setTeam]=useState('All')
  useEffect(()=>{const abort=new AbortController();setRows([]);setError('')
    checked(base+'/spatial',{signal:abort.signal}).then(r=>r.text()).then(text=>{if(!abort.signal.aborted)setRows(text.trim().split('\n').filter(Boolean).map(s=>JSON.parse(s)))}).catch(e=>{if(!abort.signal.aborted)setError(String(e))})
    return ()=>abort.abort()
  },[base,revision])
  useEffect(()=>{const v=video.current;if(!v)return;let handle=0
    const sync=()=>setTime(v.currentTime)
    const tick:VideoFrameRequestCallback=(_,meta)=>{setTime(meta.mediaTime);handle=v.requestVideoFrameCallback(tick)}
    if(v.requestVideoFrameCallback)handle=v.requestVideoFrameCallback(tick)
    else v.addEventListener('timeupdate',sync)
    v.addEventListener('seeked',sync);sync()
    return ()=>{if(handle)v.cancelVideoFrameCallback(handle);v.removeEventListener('timeupdate',sync);v.removeEventListener('seeked',sync)}
  },[video])
  const idx=rowAt(rows,time),row=rows[idx]
  const calibrated=row?.calibration!=null
  const [w,h]=row?.dimensions??[100,65]
  const paths=new Map<string,{points:string[],team:string,last:number}[]>(),bins=new Map<string,number>()
  const point=(p:Player):Pair|null=>calibrated?p.pitch:[p.image[0]*w,p.image[1]*h]
  const visible=(p:Player)=>team==='All'||p.team===team
  if(row){
    let start=idx
    while(start>0&&row.time-rows[start-1].time<=3&&rows[start-1].shot===row.shot&&rows[start-1].calibration===row.calibration)start--
    for(let i=start;i<=idx;i++)for(const p of rows[i].players.filter(visible)){
      const xy=point(p);if(!xy)continue
      const cell=Math.min(19,Math.floor(xy[0]*20/w))+','+Math.min(12,Math.floor(xy[1]*13/h))
      bins.set(cell,(bins.get(cell)??0)+1)
      const segments=paths.get(p.id)??[];let part=segments[segments.length-1]
      if(!part||part.last!==rows[i].index-1){part={points:[],team:p.team,last:0};segments.push(part)}
      part.points.push(xy.join(','));part.last=rows[i].index;paths.set(p.id,segments)
    }
  }
  const [selected,setSelected]=useState('')
  let distance=0,elapsed=0
  if(calibrated && selected && row?.players.some(p=>p.id===selected && p.pitch && visible(p))){
    for(let i=idx;i>0;i--){
      const cur=rows[i],prev=rows[i-1],dt=cur.time-prev.time
      if(row.time-prev.time>3||cur.index!==prev.index+1||dt<=0||dt>.5||prev.calibration!==row.calibration||prev.shot!==row.shot)break
      const a=cur.players.find(p=>p.id===selected)?.pitch,b=prev.players.find(p=>p.id===selected)?.pitch
      if(!a||!b)break
      distance+=Math.hypot(a[0]-b[0],a[1]-b[1]);elapsed+=dt
    }
  }
  const peak=Math.max(1,...bins.values())
  return <section className="spatial"><h2>Spatial analysis</h2>{error&&<p role="alert">{error}</p>}{row?<><p>{calibrated?'Calibrated pitch':'Image-space tracking · physical metrics unavailable'} · Frame {row.index} · {row.time.toFixed(2)} s</p>
    <div className="sp-inputs"><label>Team <select value={team} onChange={e=>setTeam(e.target.value)}>{['All','A','B','unknown'].map(t=><option key={t}>{t}</option>)}</select></label><label><input type="checkbox" checked={trails} onChange={e=>setTrails(e.target.checked)}/> Trails</label><label><input type="checkbox" checked={heat} onChange={e=>setHeat(e.target.checked)}/> Heatmap</label></div>
    <svg viewBox={`-1 -1 ${w+2} ${h+2}`} role="img" aria-label={calibrated?'Synchronized pitch positions':'Synchronized image-space positions'} style={{background:calibrated?'#183e2a':'#202a28'}}>
    {calibrated&&<g stroke="#99baa4" strokeWidth=".4" fill="none"><rect width={w} height={h}/><path d={`M${w/2},0v${h}`}/><circle cx={w/2} cy={h/2} r="9.15"/>{[0,w-16.5].map(x=><rect key={x} x={x} y={(h-40.32)/2} width="16.5" height="40.32"/>)}</g>}
    {heat&&[...bins].map(([key,count])=>{const [x,y]=key.split(',').map(Number);return <rect key={key} x={x*w/20} y={y*h/13} width={w/20} height={h/13} fill="#ffc06d" opacity={.6*count/peak}><title>{count} observations</title></rect>})}
    {trails&&[...paths].filter(([id])=>!row.players.some(p=>p.id===selected&&visible(p))||id===selected).flatMap(([id,parts])=>parts.map((part,i)=><polyline key={id+i} points={part.points.join(' ')} fill="none" stroke={colour(part.team)} strokeWidth=".45"/>))}
    {row.players.filter(visible).map(p=>{const xy=point(p);return xy&&<circle key={p.id} cx={xy[0]} cy={xy[1]} r="1" fill={colour(p.team)}><title>{p.id} · {p.team}</title></circle>})}</svg>
    <p>Green · Team A　 Blue · Team B　 Grey · Unknown. Trails and heatmap cover the preceding three seconds. Heat shows tracked observations per cell.</p>
    <label>Player trajectory <select value={row.players.some(p=>p.id===selected&&visible(p))?selected:''} onChange={e=>setSelected(e.target.value)}><option value="">All tracks</option>{row.players.filter(visible).map(p=><option key={p.id}>{p.id}</option>)}</select></label>
    {elapsed>0&&<p>Observed path {distance.toFixed(2)} m over {elapsed.toFixed(2)} s · mean speed {(distance/elapsed).toFixed(2)} m/s</p>}
    {row.metrics&&Object.entries(row.metrics).filter(([t])=>team==='All'||team===t).map(([t,m])=><p key={t}>Team {t} · {m.players} mapped players · width {m.width_m} m · depth {m.depth_m} m · mean nearest-player spacing {m.nearest_m} m</p>)}
    {calibrated&&!Object.keys(row.metrics??{}).length&&<p>Team shape needs at least two mapped players on the same team.</p>}</>:<p>{error?'Spatial data unavailable.':'Loading synchronized tracks…'}</p>}
    <Editor base={base} frames={frames} refresh={()=>setRevision(v=>v+1)}/></section>
}

