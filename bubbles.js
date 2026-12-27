export default function ({parentElement, data, setTriggerValue}) {
  const width = 1320, height = data.height
  const root = document.createElement('div')
  root.innerHTML = `
    <style>
      .canvas {overflow:auto;background:#f7f9fc;border-radius:16px}
      svg {display:block;min-width:1050px;width:100%;user-select:none;-webkit-user-select:none}
      g {cursor:grab;touch-action:none;outline:none}
      g:active {cursor:grabbing}
      g:focus-visible circle,g:hover circle {stroke:#087c87;stroke-width:4}
      text {font:14px system-ui;fill:#243653}
      .hint {font:14px system-ui;margin:0 0 10px}
    </style>
    <div class="hint">Drag a bubble to move it. Positions save on release. Use arrow keys for fine adjustments.</div>
    <div class="canvas"><svg viewBox="0 0 ${width} ${height}"></svg></div>`
  const canvas = root.querySelector('.canvas')
  const svg = root.querySelector('svg')
  const previous = parentElement.querySelector('.canvas')
  const scroll = previous?.scrollLeft
  if (previous) previous.parentNode.remove()
  parentElement.append(root)
  canvas.scrollLeft = scroll ?? (canvas.scrollWidth - canvas.clientWidth)/2

  function element(tag, parent, attrs) {
    const el = document.createElementNS(svg.namespaceURI, tag)
    for (const [k,v] of Object.entries(attrs)) el.setAttribute(k, v)
    parent.append(el)
    return el
  }
  const nodes = new Map(data.nodes.map(n => [n.id, {...n, x:n.x*width, y:n.y*height}]))
  for (const n of nodes.values()) {
    if (n.parent) n.line = element('line', svg, {stroke:n.color,'stroke-width':3})
  }
  // Paint labels above the connectors but below draggable bubbles.
  for (const n of nodes.values()) {
    if (!n.edge) continue
    const text = n.edge.replace(' / month','/mo').replace(' / quarter','/qtr').replace(' / year','/yr')
    n.tag = element('text',svg,{'text-anchor':'middle','pointer-events':'none',dy:4})
    n.tag.textContent = text
    Object.assign(n.tag.style,{fontSize:'13px',fontWeight:'600',fill:text.startsWith('+')?'#12614e':'#334155',
      paintOrder:'stroke',stroke:'#f7f9fc',strokeWidth:'7px',strokeLinejoin:'round'})
    n.tagWidth = n.tag.getComputedTextLength() || text.length*7
  }
  function positionLabel(n,p) {
    const dx = n.x-p.x, dy = n.y-p.y
    const length = Math.hypot(dx,dy)
    const ux = length ? dx/length : 1, uy = length ? dy/length : 0
    // Center on the visible segment, accounting for unequal bubble sizes.
    const along = (length+p.radius-n.radius)/2
    let x = p.x + ux*along, y = p.y + uy*along
    let angle = Math.atan2(dy,dx)*180/Math.PI
    if (angle > 90) angle -= 180
    if (angle < -90) angle += 180
    const half = n.tagWidth/2 + 6
    // Shift short labels perpendicular to the line to clear both circles.
    const offset = Math.max(...[p.radius,n.radius].map(r => {
      const gap = Math.max(0, r+(length-p.radius-n.radius)/2-half)
      return gap < r ? Math.sqrt(r*r-gap*gap)+13 : 0
    }))
    const side = ux < 0 ? -1 : 1
    x += side*uy*offset
    y -= side*ux*offset
    x = clamp(x,Math.abs(ux)*half+12,width)
    y = clamp(y,Math.abs(uy)*half+12,height)
    n.tag.setAttribute('transform',`translate(${x} ${y}) rotate(${angle})`)
  }
  function draw() {
    for (const n of nodes.values()) {
      n.group.setAttribute('transform', `translate(${n.x} ${n.y})`)
      if (n.line) {
        const p = nodes.get(n.parent)
        if (n.tag) positionLabel(n,p)
        for (const [k,v] of Object.entries({x1:p.x,y1:p.y,x2:n.x,y2:n.y}))
          n.line.setAttribute(k,v)
      }
      if (n.item) {
        const side = n.x < 230 || (n.x >= width/2 && n.x <= width-230) ? 1 : -1
        n.caption.setAttribute('transform', `translate(${side*(n.radius+9)} 0)`)
        n.caption.setAttribute('text-anchor',side < 0 ? 'end' : 'start')
      }
    }
  }
  const clamp = (x, margin, max) => Math.min(max-margin,Math.max(margin,x))
  function move(n,x,y) {
    n.x = clamp(x,n.radius+6,width)
    n.y = clamp(y,Math.max(32,n.radius+6),height)
    draw()
  }
  function save(n) {
    setTriggerValue('move',{id:n.id,point:[n.x/width,n.y/height]})
  }
  function point(e) {
    return new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse())
  }
  for (const n of nodes.values()) {
    const title = [...n.labels,n.edge].filter(Boolean).join(' · ') + (n.due ? ' · Next due: '+n.due : '')
    const g = n.group = element('g',svg,{tabindex:0,'aria-label':title})
    element('title',g,{}).textContent = title
    n.item = n.id.startsWith('item:')
    const central = !n.parent
    element('circle',g,{r:Math.max(n.radius,23),fill:'transparent'})
    element('circle',g,{r:n.radius,fill:n.item||central?n.color:'white',
                        stroke:n.item?'white':n.color,'stroke-width':3})
    n.caption = element('g',g,{'text-anchor':'middle'})
    n.labels.forEach((value,i) => {
      const t = element('text',n.caption,{y:5+(i-(n.labels.length-1)/2)*17})
      t.textContent = value
      if (!i) t.style.fontWeight = '700'
      if (central) t.style.fill = 'white'
      if (n.item) Object.assign(t.style,{paintOrder:'stroke',stroke:'#f7f9fc',strokeWidth:'4px'})
      const limit = n.item ? 172 : 2*n.radius-12
      if (t.getComputedTextLength()>limit) {
        if (!i) t.textContent = value.slice(0,n.item?21:12)+'…'
        if (t.getComputedTextLength()>limit) {
          t.setAttribute('textLength',limit)
          t.setAttribute('lengthAdjust','spacingAndGlyphs')
        }
      }
    })
    let start
    g.onpointerdown = e => {
      if (!e.isPrimary || e.button !== 0) return
      const p = point(e)
      start = {id:e.pointerId,x:n.x,y:n.y,px:p.x,py:p.y}
      g.setPointerCapture(e.pointerId)
    }
    g.onpointermove = e => {
      if (start?.id !== e.pointerId) return
      const p = point(e)
      move(n,start.x+p.x-start.px,start.y+p.y-start.py)
    }
    g.onpointerup = e => {
      if (start?.id !== e.pointerId) return
      if (start.x !== n.x || start.y !== n.y) save(n)
      start = null
    }
    g.onpointercancel = () => {
      if (start) move(n,start.x,start.y)
      start = null
    }
    g.onkeydown = e => {
      const delta = {ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key]
      if (!delta) return
      e.preventDefault()
      move(n,n.x+delta[0]*5,n.y+delta[1]*5)
    }
    g.onkeyup = e => { if (e.key.startsWith('Arrow')) save(n) }
  }
  draw()
}
