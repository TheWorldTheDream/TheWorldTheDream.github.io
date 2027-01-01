// A single plugin can start its worker and several shared model downloads in
// parallel. Keep byte counts per distinct model, never per instance/slot.
export function progressRows(events) {
  const primary = events.get(undefined);
  const models = [...events.values()].filter(event => event.model);
  const rows = [];
  if (primary && primary.stage !== 'running' && !(models.length && primary.stage === 'initialize')) rows.push(primary);
  if (models.length) {
    const finished = models.filter(event => event.stage === 'modelReady').length;
    if (finished < models.length) {
      const sum = key => models.reduce((n,event)=>n+(event[key] || 0),0);
      const downloading = models.some(event => event.stage === 'model');
      const total = downloading && models.every(event => event.total || event.stage === 'modelReady') ? sum('total') : null;
      rows.push({stage:downloading ? 'model':'decode', loaded:sum('loaded'), total, finished, count:models.length});
    }
  }
  if (!rows.length) rows.push({stage:'initialize'});
  return rows;
}

export function fileSize(bytes) {
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1048576) return (bytes/1024).toFixed(1) + ' KiB';
  return (bytes/1048576).toFixed(2) + ' MiB';
}

export function createPluginLoads(container, t, nameOf) {
  const tasks = new Map();
  let frame;
  function makeRow() {
    const row = document.createElement('div');
    row.innerHTML = '<div class="load-stats"><span role="status"></span><span></span></div><div class="load-track" role="progressbar"><i></i></div>';
    return row;
  }
  function render() {
    frame = null;
    for (const [task, {card,events}] of tasks) {
      if (!card.isConnected) continue;
      const title = task.spec ? nameOf(task.spec) : t('inspect');
      card.querySelector('strong').textContent = title;
      const cancel = card.querySelector('button');
      cancel.textContent = t('cancel');
      cancel.setAttribute('aria-label',t('cancel')+' · '+title);
      const rows = progressRows(events);
      while (card.children.length > rows.length+1) card.lastChild.remove();
      rows.forEach(({stage,loaded,total,count,finished,index},i)=>{
        const row = card.children[i+1] || card.appendChild(makeRow());
        const [label,bytes] = row.firstChild.children;
        const meter = row.lastChild;
        let step = t('load_'+stage);
        if (count > 1) step += ' '+finished+'/'+count;
        if (index > 1) step += ' '+index;
        if (label.textContent !== step) label.textContent = step;
        meter.setAttribute('aria-label',title+' · '+step);
        if (total > 0 && loaded <= total) {
          const pct = Math.floor(loaded/total*100);
          bytes.textContent = fileSize(loaded)+' / '+fileSize(total)+' · '+pct+'%';
          meter.setAttribute('aria-valuenow',String(pct));
          meter.firstChild.style.width = pct+'%';
        } else {
          // Unknown length or CPU work. Do not extrapolate from elapsed time.
          bytes.textContent = loaded ? fileSize(loaded) : loaded===0 ? t('waitingResponse') : '';
          meter.removeAttribute('aria-valuenow');
          meter.firstChild.style.removeProperty('width');
        }
        meter.setAttribute('aria-valuetext',bytes.textContent || step);
      });
    }
  }
  function schedule() { frame ??= requestAnimationFrame(render); }
  function update(task,event) {
    let item = tasks.get(task);
    if (!event) {
      if (!item) return;
      clearTimeout(item.delay);
      item.card.remove();
      tasks.delete(task);
      container.hidden = !container.children.length;
      return;
    }
    if (!item) {
      const card = document.createElement('section');
      card.innerHTML = '<header><strong dir="auto"></strong><button type="button"></button></header>';
      card.querySelector('button').onclick = task.cancel;
      const delay = setTimeout(()=>{
        container.append(card);
        container.hidden = false;
        schedule();
      },180); // Avoid flashing the HUD on a cache hit or a local mode switch.
      item = {card, delay, events:new Map()};
      tasks.set(task,item);
    }
    item.events.set(event.model,event);
    if (item.card.isConnected) schedule();
  }
  return {update, refresh:schedule};
}
