#!/usr/bin/env python3
"""Skill Hub — 跨宿主 skill 的可视化管理器（扫描 / 复制 / 启用禁用 / 命中追踪）"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import webview  # noqa: E402

from skillhub import hits as hits_mod  # noqa: E402
from skillhub import ops, scan  # noqa: E402


def _decorate_app() -> None:
    """让 python 进程显示成 Skill Hub（Dock 名称 + 图标）。"""
    try:
        from Foundation import NSBundle
        from AppKit import NSApplication, NSImage, NSProcessInfo

        NSProcessInfo.processInfo().setProcessName_("Skill Hub")
        info = NSBundle.mainBundle().infoDictionary()
        if info is not None:
            info["CFBundleName"] = "Skill Hub"
        icon = Path(__file__).resolve().parent / "assets" / "icon.icns"
        if icon.exists():
            NSApplication.sharedApplication().setApplicationIconImage_(
                NSImage.alloc().initWithContentsOfFile_(str(icon))
            )
    except Exception:
        pass


class Api:
    # ---------- 读取 ----------
    def state(self):
        skills = scan.scan_all()
        import time as _t
        try:
            us = hits_mod.usage_index()
            win = hits_mod.log_window()
        except Exception:
            us, win = {}, {"days": 0}
        return {
            "skills": skills,
            "hosts": scan.hosts_summary(),
            "disabled": ops.disabled_list(),
            "usage": us,
            "windowDays": win.get("days", 0),
            "now": int(_t.time() * 1000),
        }

    def detail(self, skill_id: str):
        try:
            return {"ok": True, **ops.read_detail(skill_id)}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def hits(self, days: int = 0, host: str = "all"):
        hs = hits_mod.all_hits(days or None, host)
        return {"ok": True, "hits": hs[:200], "stats": hits_mod.stats(hs), "count": len(hs)}

    # ---------- 写操作 ----------
    def copy_to(self, skill_id: str, host: str, mode: str = "copy", overwrite: bool = False):
        try:
            return {"ok": True, **ops.copy_skill(skill_id, host, mode, overwrite)}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def set_enabled(self, skill_id: str, enabled: bool):
        try:
            return {"ok": True, **ops.set_enabled(skill_id, enabled)}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def delete_many(self, ids: list[str]):
        try:
            return ops.delete_many(ids)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "deleted": [], "failed": [{"id": "-", "error": str(e)}]}

    def remove(self, skill_id: str):
        try:
            return {"ok": True, **ops.delete_skill(skill_id)}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def create(self, host: str, name: str, description: str):
        try:
            return {"ok": True, **ops.create_skill(host, name, description)}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def import_path(self, path: str, host: str, mode: str = "copy"):
        try:
            return {"ok": True, **ops.import_from_path(path, host, mode)}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def reveal(self, path: str):
        import subprocess

        subprocess.Popen(["open", "-R", path])
        return {"ok": True}


HTML = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
  :root{--bg:#0f1115;--card:#171a21;--line:#252a35;--text:#e8ebf0;--dim:#8b94a7;
        --accent:#4f8cff;--ok:#35c98a;--warn:#f0a43c;--bad:#ef5b6b}
  *{box-sizing:border-box}
  body{margin:0;font:14px/1.5 -apple-system,BlinkMacSystemFont,"PingFang SC","Helvetica Neue",sans-serif;
       background:var(--bg);color:var(--text);-webkit-font-smoothing:antialiased;overflow:hidden}
  header{display:flex;align-items:center;gap:10px;padding:12px 18px;border-bottom:1px solid var(--line)}
  h1{font-size:15px;margin:0;font-weight:600}
  .tabs{display:flex;gap:3px;margin-left:10px;background:#141821;padding:3px;border-radius:9px}
  .tab{padding:5px 13px;border-radius:7px;font-size:13px;color:var(--dim);cursor:pointer;border:0;background:none}
  .tab.on{background:#232a36;color:var(--text);font-weight:600}
  .spacer{flex:1}
  button{font:inherit;border:1px solid var(--line);background:#1c212b;color:var(--text);
         padding:6px 12px;border-radius:8px;cursor:pointer;transition:.15s}
  button:hover{background:#232a36;border-color:#333c4d}
  button.primary{background:var(--accent);border-color:var(--accent);color:#fff;font-weight:600}
  button.sm{padding:4px 9px;font-size:12px}
  input,select{font:inherit;background:#10141b;border:1px solid var(--line);color:var(--text);
               border-radius:8px;padding:7px 10px;outline:none}
  input:focus,select:focus{border-color:var(--accent)}
  .wrap{display:flex;height:calc(100vh - 52px)}
  aside{width:210px;border-right:1px solid var(--line);padding:12px;overflow:auto;flex-shrink:0}
  aside .h{font-size:11px;color:var(--dim);margin:12px 0 6px;letter-spacing:.5px}
  aside .item{display:flex;justify-content:space-between;padding:6px 8px;border-radius:7px;cursor:pointer;font-size:13px}
  aside .item:hover{background:#171c25}
  aside .item.on{background:#1e2430;color:#fff}
  aside .item .n{color:var(--dim);font-size:12px}
  main{flex:1;overflow:auto;padding:14px 18px}
  .bar{display:flex;gap:8px;align-items:center;margin-bottom:12px}
  .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:10px}
  .card{background:var(--card);border:1px solid var(--line);border-radius:11px;padding:12px 14px;
        display:flex;flex-direction:column;gap:6px}
  .card:hover{border-color:#333c4d}
  .card .top{display:flex;align-items:center;gap:7px}
  .card .name{font-weight:600;font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .badge{font-size:10.5px;padding:1px 6px;border-radius:5px;background:#20304a;color:#8fb6ff;flex-shrink:0}
  .badge.sys{background:#3a2a1a;color:#e7b47a}
  .badge.link{background:#1f3330;color:#66d6b4}
  .desc{color:var(--dim);font-size:12px;line-height:1.45;max-height:54px;overflow:hidden}
  .acts{display:flex;gap:6px;margin-top:4px;flex-wrap:wrap}
  .empty{color:var(--dim);text-align:center;padding:60px 0}
  table{width:100%;border-collapse:collapse;font-size:12.5px}
  th{text-align:left;color:var(--dim);font-weight:500;padding:6px 8px;border-bottom:1px solid var(--line)}
  td{padding:5px 8px;border-bottom:1px solid #1c212b;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:14px}
  .kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 14px}
  .kpi .v{font-size:19px;font-weight:600}
  .kpi .k{font-size:11px;color:var(--dim)}
  .modal{position:fixed;inset:0;background:rgba(0,0,0,.55);display:none;align-items:center;justify-content:center;padding:30px}
  .modal.on{display:flex}
  .sheet{background:#13161d;border:1px solid var(--line);border-radius:14px;width:min(820px,92vw);
         max-height:84vh;display:flex;flex-direction:column;overflow:hidden}
  .sheet .head{display:flex;align-items:center;gap:10px;padding:14px 18px;border-bottom:1px solid var(--line)}
  .sheet .body{padding:16px 18px;overflow:auto;font-size:13px;line-height:1.65}
  .sheet .body pre{white-space:pre-wrap;word-break:break-word;font:12.5px/1.6 ui-monospace,Menlo,monospace;color:#cfd6e4}
  .sheet .body h2,.sheet .body h3{margin:14px 0 6px;font-size:14px}
  .sheet .body code{background:#1c212b;padding:1px 5px;border-radius:4px}
  .chips{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px}
  .chip{padding:4px 11px;border-radius:999px;font-size:12px;border:1px solid var(--line);
        background:#141821;color:var(--dim);cursor:pointer}
  .chip.on{background:#20304a;border-color:#2f4a6e;color:#cfe0ff}
  .chk{width:15px;height:15px;accent-color:var(--accent);cursor:pointer;flex-shrink:0}
  .card.sel{border-color:#3d6fbf;background:#161d29}
  .card.sys{opacity:.55;filter:grayscale(.35)}
  .card.sys:hover{opacity:.8}
  .sysnote{font-size:11px;color:var(--dim);margin-top:2px}
  .last{font-size:11px;color:var(--dim);display:flex;align-items:center;gap:5px;margin-top:2px}
  .dot{width:6px;height:6px;border-radius:50%;display:inline-block}
  .bulk{position:fixed;left:0;right:0;bottom:0;background:#141a24;border-top:1px solid var(--line);
        padding:10px 18px;display:none;align-items:center;gap:12px;font-size:13px}
  .bulk.on{display:flex}
  .toast{position:fixed;bottom:18px;left:50%;transform:translateX(-50%);background:#1d2430;border:1px solid #2d3748;
         padding:9px 16px;border-radius:9px;font-size:13px;opacity:0;transition:.25s;pointer-events:none}
  .toast.on{opacity:1}
</style></head>
<body>
<header>
  <h1>Skill Hub</h1>
  <div class="tabs">
    <button class="tab on" id="t-skills" onclick="tab('skills')">技能</button>
    <button class="tab" id="t-hits" onclick="tab('hits')">命中</button>
    <button class="tab" id="t-new" onclick="tab('new')">新增</button>
  </div>
  <div class="spacer"></div>
  <button onclick="reload()">刷新</button>
</header>
<div class="wrap">
  <aside id="side"></aside>
  <main id="main"></main>
</div>
<div class="bulk" id="bulk"></div>
<div class="modal" id="modal"><div class="sheet">
  <div class="head"><b id="m-title"></b><div class="spacer"></div>
    <button class="sm" onclick="closeModal()">关闭</button></div>
  <div class="body" id="m-body"></div>
</div></div>
<div class="toast" id="toast"></div>
<script>
let ST={skills:[],hosts:[],disabled:[],usage:{},now:0,windowDays:0}, FILTER='all', Q='', TAB='skills', HITS=null;
let STATUS='all', SEL=new Set();
const DAY=86400000;
const lastOf=n=>(ST.usage&&ST.usage[n]?ST.usage[n].last:0)||0;
const ageDays=n=>{const t=lastOf(n); return t?Math.floor((ST.now-t)/DAY):null;};
const fmtDate=ms=>{const d=new Date(ms); return `${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;};
function touchedAge(s){
  if(!s.touched) return null;
  return Math.floor((ST.now - s.touched)/DAY);
}
function matchesStatus(s){
  if(STATUS==='all') return true;
  const days = STATUS==='unused10' ? 10 : 30;
  const t = lastOf(s.name);          // 最后使用时间（0 = 无记录）
  if(t > 0) return (ST.now - t) >= days*DAY;   // 有记录：按使用时间
  const a = touchedAge(s);                      // 无记录：按"装上多久"兜底
  return a !== null && a >= days;               // 刚装的不算，避免误伤
}
const HOST_COLOR={dsh:'#4f8cff',claude:'#c084fc',codex:'#35c98a',agents:'#f0a43c',antigravity:'#4fd1c5',cursor:'#a3b8cc'};
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

function toast(msg, bad){ const t=document.getElementById('toast');
  t.textContent=msg; t.style.color = bad?'#ef5b6b':'#e8ebf0'; t.classList.add('on');
  setTimeout(()=>t.classList.remove('on'), 2200); }

async function reload(){
  ST = await window.pywebview.api.state();
  renderSide(); renderMain();
}

function renderSide(){
  const total = ST.skills.length;
  const rows = [`<div class="item ${FILTER==='all'?'on':''}" onclick="setFilter('all')"><span>全部</span><span class="n">${total}</span></div>`];
  for(const h of ST.hosts){
    const c = ST.skills.filter(s=>s.host===h.id).length;
    const tag = !h.exists ? '<span class="badge" style="background:#33222a;color:#ef8fa0;margin-left:6px">未安装</span>'
              : (!h.writable ? '<span class="badge" style="background:#3a2a1a;color:#e7b47a;margin-left:6px">只读</span>' : '');
    rows.push(`<div class="item ${FILTER===h.id?'on':''}" onclick="setFilter('${h.id}')">
      <span><i style="display:inline-block;width:7px;height:7px;border-radius:2px;background:${HOST_COLOR[h.id]||'#666'};margin-right:6px"></i>${esc(h.name)}${tag}</span>
      <span class="n">${c}</span></div>`);
  }
  let html = `<div class="h">宿主</div>` + rows.join('');
  if(ST.disabled.length){
    html += `<div class="h">已禁用 · ${ST.disabled.length}</div>`;
    html += ST.disabled.map(d=>`<div class="item" onclick="reEnable('${d.id}')">
      <span style="opacity:.7">${esc(d.name)}</span><span class="n">启用</span></div>`).join('');
  }
  document.getElementById('side').innerHTML = html;
}

function hostOf(id){ return ST.hosts.find(h=>h.id===id) || {writable:false, exists:false}; }
function setFilter(f){ FILTER=f; HITS=null; renderSide(); renderMain(); }

function renderMain(){
  if(TAB==='hits') return renderHits();
  if(TAB==='new') return renderNew();
  const list = ST.skills.filter(s =>
    (FILTER==='all'||s.host===FILTER) &&
    matchesStatus(s) &&
    (!Q || (s.name+' '+s.description).toLowerCase().includes(Q.toLowerCase())));
  const chips = [['all','全部'],['unused10','10 天没用过'],['unused30','30 天没用过']]
      .map(([k,label])=>`<button class="chip ${STATUS===k?'on':''}" onclick="setStatus('${k}')">${label}</button>`).join('');
  const main = document.getElementById('main');
  main.innerHTML = `
    <div class="chips">${chips}
      <span style="color:var(--dim);font-size:11px;align-self:center;margin-left:6px">
        有使用记录按记录算；无记录时按装上多久兜底，刚装的不算
      </span></div>
    <div class="bar">
      <input id="q" placeholder="搜索 name / description" value="${esc(Q)}" style="width:280px"
             oninput="Q=this.value;renderMain()">
      <span style="color:var(--dim);font-size:12px">${list.length} 个</span>
    </div>
    ${list.length? `<div class="grid">${list.map(card).join('')}</div>` : '<div class="empty">没有匹配的 skill</div>'}`;
  renderBulk();
}

function setStatus(k){ STATUS=k; SEL.clear(); renderMain(); }

function toggleSel(id, on, name){
  on ? SEL.add(id) : SEL.delete(id);
  const card=document.getElementById('card-'+id);
  if(card) card.classList.toggle('sel', on);
  renderBulk();
}

function renderBulk(){
  const bar=document.getElementById('bulk');
  if(!SEL.size){ bar.classList.remove('on'); bar.innerHTML=''; return; }
  const names=[...SEL].map(id=>id.split(':').slice(1).join(':'));
  bar.classList.add('on');
  bar.innerHTML=`<span>已选 <b>${SEL.size}</b> 个</span>
    <span style="color:var(--dim);font-size:12px;max-width:52%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
      ${esc(names.slice(0,6).join('、'))}${names.length>6?' …':''}</span>
    <div class="spacer"></div>
    <button onclick="SEL.clear();renderMain()">取消</button>
    <button class="primary" style="background:#c0392b;border-color:#c0392b" onclick="bulkDelete()">移到回收站</button>`;
}

async function bulkDelete(){
  const ids=[...SEL];
  const names=ids.map(id=>id.split(':').slice(1).join(':'));
  if(!confirm(`将把 ${ids.length} 个 skill 移到回收站（可恢复）？\n\n${names.slice(0,15).join('\n')}${names.length>15?'\n…':''}`)) return;
  const r=await window.pywebview.api.delete_many(ids);
  const okN=(r.deleted||[]).length, badN=(r.failed||[]).length;
  toast(`已删除 ${okN} 个${badN?`，失败 ${badN} 个`:''}`, badN>0);
  SEL.clear(); HITS=null; await reload();
}

function card(s){
  const others = ST.hosts.filter(h=>h.id!==s.host && h.writable);
  const opts = others.map(h=>`<option value="${h.id}">${esc(h.name)}</option>`).join('');
  const selfW = hostOf(s.host).writable;
  const dis = (cond, label) => cond ? `<button class="sm" disabled title="该宿主不可写">${label}</button>` : '';
  const copyBtn = others.length
      ? `<button class="sm" onclick="copyTo('${s.id}')">复制到</button>`
      : `<button class="sm" disabled title="没有其他可写宿主">复制到</button>`;
  const t = lastOf(s.name);
  const age = ageDays(s.name);
  const lastLine = t
    ? `<div class="last"><i class="dot" style="background:${age>30?'#f0a43c':(age>10?'#8b94a7':'#35c98a')}"></i>
         最后命中 ${fmtDate(t)}（${age} 天前）${(ST.usage[s.name]||{}).count?`· ${ST.usage[s.name].count} 次`:''}</div>`
    : `<div class="last"><i class="dot" style="background:#3a4152"></i>无使用记录</div>`;
  const ta = touchedAge(s);
  const touchLine = ta===null ? '' :
    `<div class="last"><i class="dot" style="background:${ta>=90?'#ef5b6b':(ta>=30?'#f0a43c':'#3a4152')}"></i>
       最后修改 ${ta===0?'今天':ta+' 天前'}</div>`;
  const sel = SEL.has(s.id);
  return `<div class="card ${sel?'sel':''} ${s.isSystem?'sys':''}" id="card-${s.id}">
    <div class="top">
      <input type="checkbox" class="chk" ${s.isSystem?'disabled title="内置 skill 不可删"':''}
             ${sel?'checked':''} onchange="toggleSel('${s.id}',this.checked)">
      <i style="width:7px;height:7px;border-radius:2px;background:${HOST_COLOR[s.host]||'#666'}"></i>
      <span class="name" title="${esc(s.name)}">${esc(s.name)}</span>
      ${s.isLink?'<span class="badge link">链接</span>':''}
      ${s.isSystem?'<span class="badge sys">内置</span>':''}
      ${s.alsoIn.length?`<span class="badge">+${s.alsoIn.length}</span>`:''}
    </div>
    <div class="desc">${esc(s.description)||'<i>无描述</i>'}</div>
    ${lastLine}
    ${touchLine}
    ${s.isSystem?'<div class="sysnote">内置 skill · 随宿主一起更新，只能看，不能禁用或删除</div>':''}
    <div class="acts">
      <button class="sm" onclick="detail('${s.id}')">详情</button>
      <select id="sel-${s.id}" class="sm" style="padding:4px 6px;font-size:12px">${opts}</select>
      ${copyBtn}
      ${s.isSystem?'<button class="sm" disabled title="内置 skill 不可禁用">禁用</button>'
                 :(selfW?`<button class="sm" onclick="disable('${s.id}')">禁用</button>`:dis(true,'禁用'))}
      ${s.isSystem?'<button class="sm" disabled title="内置 skill 不可删除">删除</button>'
                 :(selfW?`<button class="sm" onclick="remove('${s.id}')" style="color:#ef5b6b">删除</button>`:dis(true,'删除'))}
    </div></div>`;
}

async function detail(id){
  const r = await window.pywebview.api.detail(id);
  if(!r.ok) return toast('读取失败：'+r.error, true);
  const it=r.item;
  document.getElementById('m-title').textContent = it.name;
  const files = r.files.map(f=>`${esc(f.name)} <span style="color:var(--dim)">(${f.bytes}B)</span>`).join(' · ');
  document.getElementById('m-body').innerHTML =
    `<div style="color:var(--dim);font-size:12px;margin-bottom:10px">
       宿主 ${esc(it.hostName)} · ${esc(it.path)}<br>文件：${files}</div>
     <pre>${esc(r.text)}</pre>`;
  document.getElementById('modal').classList.add('on');
}
function closeModal(){ document.getElementById('modal').classList.remove('on'); }

async function copyTo(id){
  const host = document.getElementById('sel-'+id).value;
  const mode = confirm('确定要复制到该宿主吗？\n\n点「确定」= 复制实体文件\n点「取消」= 改为软链接') ? 'copy' : 'link';
  const r = await window.pywebview.api.copy_to(id, host, mode, true);
  r.ok ? toast('已'+(mode==='copy'?'复制':'链接')+'到 '+host) : toast(r.error, true);
  reload();
}
async function disable(id){ const r=await window.pywebview.api.set_enabled(id,false);
  r.ok?toast('已禁用'):toast(r.error,true); reload(); }
async function reEnable(id){ const r=await window.pywebview.api.set_enabled(id,true);
  r.ok?toast('已启用'):toast(r.error,true); reload(); }
async function remove(id){ if(!confirm('删除到回收站？可从 ~/.skillhub/trash 恢复')) return;
  const r=await window.pywebview.api.remove(id); r.ok?toast('已移入回收站'):toast(r.error,true); reload(); }

async function renderHits(){
  const main=document.getElementById('main');
  if(!HITS){ main.innerHTML='<div class="empty">统计中…</div>';
    HITS = await window.pywebview.api.hits(0, FILTER); }
  if(!HITS.ok) return main.innerHTML='<div class="empty">读取失败</div>';
  const s=HITS.stats;
  const rows = Object.entries(s.bySkill).map(([k,v])=>`<tr><td>${esc(k)}</td><td style="text-align:right">${v}</td></tr>`).join('');
  const list = HITS.hits.slice(0,80).map(h=>`<tr>
      <td style="width:104px;color:var(--dim)">${esc(h.timeText||'')}</td>
      <td style="width:64px">${esc(h.hostName)}</td>
      <td>${esc(h.skill)}</td>
      <td style="color:var(--dim)">${esc(h.event||'')}</td>
      <td style="width:26px;text-align:center" title="${h.exact?'精确命中':'推测命中'}"><i style="display:inline-block;width:7px;height:7px;border-radius:50%;background:${h.exact?'#35c98a':'#f0a43c'}"></i></td></tr>`).join('');
  main.innerHTML = `
    <div class="kpis">
      <div class="kpi"><div class="v">${s.total}</div><div class="k">命中总数${FILTER==='all'?'':'（'+ (ST.hosts.find(h=>h.id===FILTER)?.name||FILTER) +'）'}</div></div>
      <div class="kpi"><div class="v">${Object.keys(s.bySkill).length}</div><div class="k">涉及 skill</div></div>
      <div class="kpi"><div class="v">${s.sessions}</div><div class="k">会话数</div></div>
      <div class="kpi"><div class="v">${Object.keys(s.byDay).length}</div><div class="k">活跃天数</div></div>
    </div>
    <div style="display:grid;grid-template-columns:0.9fr 1.6fr;gap:12px">
      <div class="card" style="gap:2px"><div style="font-size:12px;color:var(--dim);margin-bottom:6px">按 skill</div>
        <table><tbody>${rows||'<tr><td style="color:var(--dim)">无</td></tr>'}</tbody></table></div>
      <div class="card" style="gap:2px"><div style="font-size:12px;color:var(--dim);margin-bottom:6px">最近命中事件</div>
        <table><tbody>${list||'<tr><td style="color:var(--dim)">无</td></tr>'}</tbody></table></div>
    </div>`;
}

function renderNew(){
  const opts = ST.hosts.filter(h=>h.writable).map(h=>`<option value="${h.id}">${esc(h.name)}</option>`).join('')
             || '<option value="">没有可写宿主</option>';
  document.getElementById('main').innerHTML = `
    <div class="card" style="max-width:620px">
      <div style="font-size:13px;color:var(--dim);margin-bottom:8px">新建 skill</div>
      <select id="n-host" style="margin-bottom:8px">${opts}</select>
      <input id="n-name" placeholder="名字（目录名，英文，如 my-skill）" style="margin-bottom:8px">
      <input id="n-desc" placeholder="一句话描述：什么时候用它" style="margin-bottom:10px">
      <button class="primary" onclick="createSkill()">创建</button>
    </div>
    <div class="card" style="max-width:620px;margin-top:12px">
      <div style="font-size:13px;color:var(--dim);margin-bottom:8px">从本地目录导入</div>
      <input id="i-path" placeholder="/Users/you/path/to/some-skill（含 SKILL.md）" style="margin-bottom:8px">
      <select id="i-host" style="margin-bottom:10px">${opts}</select>
      <button onclick="importSkill()">导入</button>
    </div>`;
}
async function createSkill(){
  const host=document.getElementById('n-host').value;
  const name=document.getElementById('n-name').value.trim();
  const desc=document.getElementById('n-desc').value.trim();
  if(!name) return toast('请填名字', true);
  const r=await window.pywebview.api.create(host,name,desc);
  r.ok?toast('已创建'):toast(r.error,true);
  reload();
}
async function importSkill(){
  const host=document.getElementById('i-host').value;
  const p=document.getElementById('i-path').value.trim();
  if(!p) return toast('请填路径', true);
  const r=await window.pywebview.api.import_path(p,host,'copy');
  r.ok?toast('已导入'):toast(r.error,true);
  reload();
}

function tab(t){
  TAB=t; HITS=null;
  ['skills','hits','new'].forEach(k=>document.getElementById('t-'+k).classList.toggle('on',k===t));
  renderMain();
}
window.addEventListener('pywebviewready',()=>reload());
</script></body></html>
"""


def main() -> None:
    _decorate_app()
    html = HTML
    # 调试用：SKILLHUB_TAB=hits|new 直接打开某个页签
    import os

    start_tab = os.environ.get("SKILLHUB_TAB")
    if start_tab in ("hits", "new"):
        html = html.replace("TAB='skills'", f"TAB='{start_tab}'", 1)
        html = html.replace('<button class="tab on" id="t-skills"', '<button class="tab" id="t-skills"')
        html = html.replace(f'<button class="tab" id="t-{start_tab}"', f'<button class="tab on" id="t-{start_tab}"')
    pre = os.environ.get("SKILLHUB_PRESELECT")
    if pre:
        ids = ",".join(f'"{i.strip()}"' for i in pre.split(",") if i.strip())
        html = html.replace("let STATUS='all', SEL=new Set();", f"let STATUS='all', SEL=new Set([{ids}]);", 1)
    start_status = os.environ.get("SKILLHUB_STATUS")
    if start_status in ("all", "unused10", "unused30"):
        html = html.replace("STATUS='all'", f"STATUS='{start_status}'", 1)
    start_filter = os.environ.get("SKILLHUB_FILTER")
    if start_filter:
        html = html.replace("FILTER='all'", f"FILTER='{start_filter}'", 1)

    webview.create_window(
        "Skill Hub",
        html=html,
        js_api=Api(),
        width=1080,
        height=720,
        min_size=(860, 560),
        background_color="#0f1115",
    )
    webview.start()


if __name__ == "__main__":
    main()
