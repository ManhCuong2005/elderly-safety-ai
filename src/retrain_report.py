"""Create a single offline review page referencing original local MP4s."""
import json

from .storage import atomic, read_json, rows, safe

OUT = safe("reports/v3")
# Mẫu trang xem lại kết quả v3, dữ liệu được chèn ở bước xuất báo cáo.
PAGE = r"""<!doctype html>
<html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>CameraAI · Hồ sơ thử nghiệm v3</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#122f47;background:#f2f6fa;font:16px/1.5 "Segoe UI",sans-serif}
main,header{width:min(1160px,94%);margin:auto}header{display:flex;justify-content:space-between;align-items:center;padding:20px 0}
header strong{font-size:20px;letter-spacing:-.6px}a{color:#096769}header a{margin-left:20px}
main{padding-bottom:32px}h1,h2,p{margin:0 0 12px}h1{font-size:clamp(25px,3.1vw,39px);letter-spacing:-1px;line-height:1.22}
h2{font-size:20px}p{max-width:76ch}section{background:#fff;border-radius:13px;padding:24px}
.summary{display:grid;grid-template-columns:1.6fr 1fr;align-items:center;gap:36px;margin-bottom:18px}
.bar{display:flex;height:18px;gap:3px;overflow:hidden;border-radius:4px;margin:10px 0 14px}.bar i{background:var(--c);flex:var(--n)}
.key{display:grid;grid-template-columns:1fr 1fr;gap:6px;font-size:14px}.key span:before{content:"";display:inline-block;background:var(--c);width:10px;height:10px;margin-right:8px;border-radius:2px}
.lab{display:grid;grid-template-columns:1fr 1.12fr;gap:18px;align-items:start}.view{background:#112e45;color:white}
video{background:#091f30;width:100%;height:clamp(270px,41vh,480px);display:block;border-radius:6px;margin-bottom:14px}
button,select,input{font:inherit;color:inherit;background:white;border:1px solid #b6c9d6;border-radius:6px;cursor:pointer;padding:8px 11px}
input{cursor:text;min-width:0;width:100%}button:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid #d09a23}
.tools{display:flex;gap:8px;margin-bottom:10px}.tools>*{min-width:0;flex:1}.tools select{flex:1.3}
#list{max-height:495px;overflow:auto}#list button{width:100%;text-align:left;background:transparent;border:0;border-bottom:1px solid #dae4ed;display:flex;align-items:center;justify-content:space-between;gap:5px;padding:12px}
#list button.selected{background:#d4f2ef;color:#074e53}#list button:hover{background:#e2f4f6}
small{display:block;font-size:14px;color:#4d677b}#list button b{font-weight:600}#list button span:last-child{text-align:right}
#marks{display:flex;flex-wrap:wrap;gap:7px;margin-bottom:10px}#marks button{color:#102f46;background:#aeebe5;border:0;font-size:14px}
#marks button.alarm{background:#ffd691}#reason{font-size:15px;color:#dfecf4}#source{color:#aeebe5}
#count{margin:8px 0}footer{margin:15px 0;color:#496579;font-size:14px}
@media(max-width:780px){.summary,.lab{display:block}.view{margin-bottom:12px}section{padding:15px}header{font-size:14px}header a{margin-left:10px}#list{max-height:360px}#list button{font-size:14px}video{height:300px}.tools{flex-wrap:wrap}.tools input{flex-basis:100%}}
</style>
<header><strong>CameraAI</strong><div><a href="audit.csv">Kiểm kê CSV</a><a href="test_cases.csv">Kết quả test</a></div></header>
<main>
<section class="summary"><div><h1>Phát hiện 1 trong 3 ca ngã</h1>
<p>Trên 50 video kiểm thử, v3 và model cũ cùng bỏ sót 2 ca. Mỗi model báo giả 1 lần trong 17 phút 59 giây sinh hoạt và phát thêm 1 cảnh báo ngoài khoảng chấm.</p>
<small>Chỉ 2 người có ca ngã trong tập test. CameraAI vẫn dùng model cũ theo mặc định.</small></div>
<div><b>450 video gốc</b><div class="bar" aria-hidden="true"></div><div class="key"></div></div></section>
<div class="lab">
<section class="view"><h2 id="name"></h2><video controls muted playsinline preload="metadata"></video><div id="marks"></div><p id="reason"></p><a id="source" target="_blank" rel="noopener">Mở MP4 gốc</a></section>
<section><h2>Tra cứu video</h2><p>Chỉ liệt kê các MP4 còn trên máy. Số liệu ở trên ghi nhận toàn bộ lần thử v3.</p>
<div class="tools"><select id="filter" aria-label="Nhãn"><option value="Fall">Té ngã</option><option value="No_Fall">Bình thường</option><option value="uncertain">Chưa rõ</option><option value="duplicate">Trùng tệp</option><option value="">Mọi nhãn</option></select>
<select id="group" aria-label="Tập dữ liệu"><option value="">Mọi tập</option><option value="train">Train</option><option value="validation">Validation</option><option value="test">Test</option><option value="reserved">Để riêng</option></select>
<input id="search" type="search" aria-label="Tìm video" placeholder="Tìm video"></div>
<small id="count" aria-live="polite"></small><div id="list"></div></section></div>
<footer>VARISHTA-MM50 v5 của Abha Tewari và Dhananjay Kalbande. Mốc thời gian được ước lượng từ các khung hình mẫu. Nhãn v3 chưa được chuyên gia xác nhận. Video phát trực tiếp từ thư mục dữ liệu trên máy.</footer>
</main>
<script>
const data=__DATA__, $=id=>document.getElementById(id), player=document.querySelector('video')
const groups={train:'Train',validation:'Validation',test:'Test',reserved:'Để riêng','':'Ngoài tập'}
const labels={Fall:'Té ngã',No_Fall:'Bình thường',duplicate:'Trùng tệp',uncertain:'Chưa rõ'}
for(const [label,n,c] of [['Dùng trong v3',234,'#087e77'],['Để riêng',48,'#5169ab'],['Chưa rõ',118,'#c18422'],['Trùng tệp',50,'#889eac']]){
 const i=document.createElement('i'),s=document.createElement('span')
 for(const el of [i,s])el.style.setProperty('--c',c)
 i.style.setProperty('--n',n);s.textContent=n+' '+label
 document.querySelector('.bar').append(i);document.querySelector('.key').append(s)
}
function mark(text,t,alarm=false){
 const btn=document.createElement('button')
 btn.textContent=text+' '+Number(t).toFixed(2).replace('.',',')+' s'
 if(alarm)btn.className='alarm'
 btn.onclick=()=>{player.currentTime=Math.max(0,+t-.8);player.play().catch(()=>{})}
 $('marks').append(btn)
}
function select(r,button,scroll){
 document.querySelector('.selected')?.classList.remove('selected')
 button.classList.add('selected')
 $('name').textContent=r.video_id
 $('reason').textContent=r.reason+(r.duplicate_of?' · '+r.duplicate_of:'')
 $('marks').replaceChildren()
 if(r.label==='Fall'){mark('Mất thăng bằng',r.onset_s);mark('Chạm sàn',r.impact_s)}
 for(const t of r.alarms||[])mark('V3 cảnh báo',t,true)
 $('source').href='../../'+r.relative_path
 player.pause();player.onloadedmetadata=()=>{player.currentTime=Math.max(0,Number(r.onset_s||r.alarms?.[0]||0)-1.4)}
 player.src=$('source').href
 if(scroll && innerWidth<=780)document.querySelector('.view').scrollIntoView()
}
function draw(){
 const q=$('search').value.trim().toLowerCase(),f=$('filter').value,g=$('group').value
 const items=data.filter(r=>(!f||f===(r.label||r.decision))&&(!g||g===r.split)&&(r.video_id+' '+r.subject_id).toLowerCase().includes(q))
 $('count').textContent=items.length?items.length+' video · chọn một dòng để xem':'Không có video phù hợp. Hãy đổi bộ lọc.'
 $('list').replaceChildren();$('list').scrollTop=0
 for(const r of items){
  const b=document.createElement('button'),l=document.createElement('span'),t=document.createElement('b'),s=document.createElement('small'),result=document.createElement('span')
  t.textContent=r.video_id;s.textContent=groups[r.split]+' · '+labels[r.label||r.decision]
  l.append(t,s);result.textContent=r.outcome||(r.impact_s?Number(r.impact_s).toFixed(2).replace('.',',')+' s':'Xem')
  b.append(l,result);b.onclick=()=>select(r,b,true);$('list').append(b)
 }
 if(items.length)select(items[0],$('list').firstChild,false)
 else{player.pause();player.removeAttribute('src');player.load();$('source').removeAttribute('href');$('name').textContent='Chưa chọn video';$('marks').replaceChildren();$('reason').textContent=''}
}
for(const id of ['filter','group','search'])$(id).oninput=draw
draw()
</script></html>"""


if __name__ == "__main__":
    # Chỉ tạo liên kết phát lại cho các video còn trên máy.
    data = [row for row in rows(OUT/"audit.csv") if safe(row["relative_path"]).is_file()]
    results = read_json(OUT/"test.json")
    test = results["v3"]
    # This page includes editorial conclusions for a single, frozen experiment.
    if test["model_id"] != "v3-c88f60d27164" or results["pilot"]["model_id"] != "pilot-93aa2711b8e0":
        raise ValueError("Update the report narrative for the new models before publishing")
    # Ghép kết quả từng ca với dòng kiểm kê tương ứng bằng mã video.
    cases = {c["video_id"]:c for c in test["per_video"]}
    for row in data:
        path = safe(row["relative_path"])
        if not path.is_relative_to(safe("data/raw")) or not path.is_file():
            raise ValueError(path)
        if row["video_id"] in cases:
            c = cases[row["video_id"]]
            row["alarms"] = c["alarms_s"]
            if c["label"] == "Fall":
                row["outcome"] = "Phát hiện" if c["matched_s"] is not None else "Bỏ sót"
            elif c["alarms_s"]:
                row["outcome"] = "Báo giả"
    data.sort(key=lambda r:(r["split"] != "test", not r.get("outcome"), r["video_id"]))
    # Mã hóa dấu nhỏ hơn để nội dung nhãn không đóng thẻ script của báo cáo.
    content = json.dumps(data, ensure_ascii=False).replace("<", r"\u003c")
    atomic(OUT/"index.html", PAGE.replace("__DATA__", content).encode("utf-8"))
