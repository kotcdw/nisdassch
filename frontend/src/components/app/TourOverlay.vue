<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { tour, currentStep, next, back, skip, finish } from '@/lib/tour'

const rect = ref<DOMRect | null>(null)
const pos = ref({ top: 0, left: 0, place: 'bottom' as string })
const cardEl = ref<HTMLElement | null>(null)
let target: HTMLElement | null = null
let ro: ResizeObserver | null = null
let tries = 0
const PAD = 8

const total = computed(() => tour.steps.length)
const idx = computed(() => tour.index)
const step = computed(() => currentStep.value)
const isLast = computed(() => idx.value === total.value - 1)
const progress = computed(() => total.value ? Math.round(((idx.value + 1) / total.value) * 100) : 0)

function clearTarget() { if (target) { target.removeEventListener('click', onTargetClick, true); target.classList.remove('tour-target') } target = null }
function onTargetClick() { if (step.value?.action === 'click') { window.setTimeout(() => next(), 350) } }

async function locate() {
  clearTarget(); rect.value = null
  const s = step.value; if (!s) return
  if (!s.target) { pos.value = { top: window.innerHeight / 2, left: window.innerWidth / 2, place: 'center' }; return }
  const el = document.querySelector<HTMLElement>(`[data-tour="${s.target}"]`)
  if (!el) { if (tries++ < 20) { window.setTimeout(locate, 150); return } tries = 0; next(); return }   // not rendered → skip
  tries = 0; target = el
  el.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'smooth' })
  await new Promise(r => setTimeout(r, 260))
  rect.value = el.getBoundingClientRect(); el.classList.add('tour-target')
  if (s.action === 'click') el.addEventListener('click', onTargetClick, true)
  await nextTick(); place()
}
function place() {
  const r = rect.value; if (!r) return
  const c = cardEl.value; const cw = c?.offsetWidth || 352; const ch = c?.offsetHeight || 190
  const vw = window.innerWidth, vh = window.innerHeight
  const GAP = 16, EDGE = 16, SAFE_TOP = 80          // SAFE_TOP keeps the card clear of the fixed top bar
  const fits = { bottom: r.bottom + ch + GAP < vh - EDGE, top: r.top - ch - GAP > SAFE_TOP,
                 right: r.right + cw + GAP < vw - EDGE, left: r.left - cw - GAP > EDGE }

  // A target taller than ~55% of the screen (a whole table or grid) leaves no good side:
  // float the card over the dim, clear of the target's left edge where possible.
  if (r.height > vh * 0.55 && !fits.right && !fits.left) {
    const top = Math.min(vh - ch - EDGE, Math.max(SAFE_TOP, r.top + r.height / 2 - ch / 2))
    pos.value = { top, left: Math.max(EDGE, vw - cw - 28), place: 'float' }
    return
  }

  let p = step.value?.placement || 'auto'
  if (p === 'auto' || !fits[p as keyof typeof fits]) {
    p = (['bottom', 'top', 'right', 'left'] as const).find(k => fits[k]) || 'bottom'
  }
  let top = 0, left = 0
  if (p === 'bottom') { top = r.bottom + GAP; left = r.left + r.width / 2 - cw / 2 }
  else if (p === 'top') { top = r.top - ch - GAP; left = r.left + r.width / 2 - cw / 2 }
  else if (p === 'right') { top = r.top + r.height / 2 - ch / 2; left = r.right + GAP }
  else { top = r.top + r.height / 2 - ch / 2; left = r.left - cw - GAP }
  left = Math.max(EDGE, Math.min(left, vw - cw - EDGE))
  top = Math.max(SAFE_TOP, Math.min(top, vh - ch - EDGE))
  pos.value = { top, left, place: p }
}
function onResize() { if (target) { rect.value = target.getBoundingClientRect(); place() } }
function onKey(e: KeyboardEvent) { if (!tour.active) return; if (e.key === 'Escape') skip(); if (e.key === 'ArrowRight' || e.key === 'Enter') { if (step.value?.action !== 'click') next() } if (e.key === 'ArrowLeft') back() }
watch(() => [tour.active, tour.index], () => { if (tour.active) locate(); else clearTarget() })
onMounted(() => { window.addEventListener('resize', onResize); window.addEventListener('scroll', onResize, true); window.addEventListener('keydown', onKey); ro = new ResizeObserver(() => place()); })
onBeforeUnmount(() => { clearTarget(); window.removeEventListener('resize', onResize); window.removeEventListener('scroll', onResize, true); window.removeEventListener('keydown', onKey); ro?.disconnect() })
watch(cardEl, el => { ro?.disconnect(); if (el) ro?.observe(el) })
const hole = computed(() => rect.value ? { x: rect.value.left - PAD, y: rect.value.top - PAD, w: rect.value.width + PAD * 2, h: rect.value.height + PAD * 2 } : null)
/** Dim panels around the cut-out; with no target the whole screen dims. */
const panels = computed(() => {
  const h = hole.value
  const px = (n: number) => `${Math.max(0, Math.round(n))}px`
  if (!h) return { t: { inset: '0' }, b: { display: 'none' }, l: { display: 'none' }, r: { display: 'none' } }
  return {
    t: { top: '0', left: '0', right: '0', height: px(h.y) },
    b: { top: px(h.y + h.h), left: '0', right: '0', bottom: '0' },
    l: { top: px(h.y), left: '0', width: px(h.x), height: px(h.h) },
    r: { top: px(h.y), left: px(h.x + h.w), right: '0', height: px(h.h) },
  }
})
function onDimClick() { if (step.value?.action !== 'click') next() }
</script>

<template>
  <Teleport to="body">
    <Transition name="tfade">
      <div v-if="tour.active && step" class="tour" :class="{ interactive: step.action === 'click' }">
        <!-- four-panel spotlight: a dim frame around the highlighted element.
             Nothing covers the hole, so clicks reach the target with no pointer-events tricks. -->
        <div class="tour-dim t" :style="panels.t" @click="onDimClick"></div>
        <div class="tour-dim b" :style="panels.b" @click="onDimClick"></div>
        <div class="tour-dim l" :style="panels.l" @click="onDimClick"></div>
        <div class="tour-dim r" :style="panels.r" @click="onDimClick"></div>
        <div v-if="hole" class="tour-ring" :style="{ top: hole.y + 'px', left: hole.x + 'px', width: hole.w + 'px', height: hole.h + 'px' }"></div>

        <div ref="cardEl" class="tour-card" :key="idx" :class="[pos.place]" :style="pos.place === 'center' ? { top: '50%', left: '50%', transform: 'translate(-50%,-50%)' } : { top: pos.top + 'px', left: pos.left + 'px' }" role="dialog" :aria-label="`${tour.active.title} walkthrough`">
          <div class="tour-progress" aria-hidden="true"><i :style="{ width: progress + '%' }"></i></div>
          <header>
            <span class="tour-eyebrow">{{ tour.active.title }}</span>
            <span class="tour-step">{{ idx + 1 }} of {{ total }}</span>
            <button class="tour-x" @click="skip" aria-label="End walkthrough"><i class="fa-solid fa-xmark"></i></button>
          </header>
          <h3>{{ step.title }}</h3>
          <p>{{ step.body }}</p>
          <div v-if="step.action === 'click'" class="tour-action"><i class="fa-solid fa-hand-pointer"></i> {{ step.actionLabel || 'Click the highlighted element to continue' }}</div>
          <footer>
            <button class="tour-end" @click="skip">End tour</button>
            <div class="btns">
              <button v-if="idx > 0" class="tour-btn ghost" @click="back">Back</button>
              <button v-if="step.action !== 'click'" class="tour-btn primary" @click="next">{{ isLast ? 'Finish' : 'Next' }}</button>
              <button v-else class="tour-btn ghost" @click="next">Skip step</button>
            </div>
          </footer>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.tour { position:fixed; inset:0; z-index:200; font-family:var(--nis-font-body); }
.tour-dim { position:absolute; background:rgba(11,22,64,.58); backdrop-filter:blur(1px); transition:all .22s ease; }
@media (prefers-reduced-motion: reduce) { .tour-dim { transition:none; } }
.tour-ring { position:absolute; z-index:202; border-radius:14px; box-shadow:0 0 0 2px #fff, 0 0 0 6px rgba(159,217,189,.5), 0 20px 60px rgba(0,0,0,.35); pointer-events:none; animation:ring 1.8s ease-in-out infinite; }
@keyframes ring { 0%,100% { box-shadow:0 0 0 2px #fff, 0 0 0 6px rgba(159,217,189,.5), 0 20px 60px rgba(0,0,0,.35) } 50% { box-shadow:0 0 0 2px #fff, 0 0 0 9px rgba(159,217,189,.22), 0 20px 60px rgba(0,0,0,.35) } }
.tour-card { position:absolute; z-index:210; width:352px; max-width:calc(100vw - 24px); background:#fff; border-radius:15px; box-shadow:0 26px 70px rgba(8,14,38,.42); padding:20px 18px 14px; overflow:hidden; }
.tour-progress { position:absolute; top:0; left:0; right:0; height:3px; background:#eef1f7; }
.tour-progress i { display:block; height:100%; background:var(--nis-green); transition:width .3s ease; }
.tour-card header { display:flex; align-items:center; gap:8px; margin-bottom:8px; }
.tour-eyebrow { flex:1; font-size:10.5px; font-weight:800; letter-spacing:1.3px; text-transform:uppercase; color:var(--nis-green); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.tour-step { font-size:11px; font-weight:600; color:var(--nis-muted); font-variant-numeric:tabular-nums; }
.tour-x { width:26px; height:26px; border-radius:50%; border:0; background:var(--nis-bg); color:var(--nis-muted); font-size:12px; cursor:pointer; display:grid; place-items:center; flex-shrink:0; transition:background .15s, color .15s; }
.tour-x:hover { background:#e7ebf3; color:var(--nis-ink); }
.tour-x:focus-visible { outline:2px solid var(--nis-royal); outline-offset:1px; }
.tour-card h3 { font-family:var(--nis-font-display); font-size:19px; font-weight:800; color:var(--nis-navy); line-height:1.22; margin-bottom:6px; }
.tour-card p { font-size:13.5px; line-height:1.6; color:var(--nis-ink-2); }
.tour-action { margin-top:11px; font-size:12.5px; font-weight:700; color:var(--nis-brand); background:var(--nis-brand-soft); border-radius:9px; padding:8px 10px; display:flex; gap:8px; align-items:center; line-height:1.4; }
.tour-card footer { display:flex; justify-content:space-between; align-items:center; gap:10px; margin-top:16px; }
.tour-end { border:0; background:transparent; padding:4px 2px; font:inherit; font-size:12px; font-weight:600; color:var(--nis-muted); cursor:pointer; border-radius:5px; }
.tour-end:hover { color:var(--nis-ink-2); text-decoration:underline; text-underline-offset:2px; }
.tour-end:focus-visible { outline:2px solid var(--nis-royal); outline-offset:2px; }
.btns { display:flex; gap:8px; }
.tour-btn { height:35px; padding:0 14px; border-radius:9px; font:inherit; font-size:13px; font-weight:700; cursor:pointer; border:0; }
.tour-btn.primary { background:var(--nis-grad-primary); color:#fff; box-shadow:0 6px 14px rgba(27,47,134,.26); }
.tour-btn.primary:hover { box-shadow:0 10px 20px rgba(27,47,134,.34); }
.tour-btn.ghost { background:#fff; color:var(--nis-ink-2); border:1.5px solid var(--nis-line-2); }
.tour-btn.ghost:hover { background:var(--nis-bg); color:var(--nis-navy); }
.tour-btn:focus-visible { outline:2px solid var(--nis-royal); outline-offset:2px; }
.tour-card { animation:tstep .18s ease-out; }   /* no fill-mode: the card is never left invisible */
@keyframes tstep { from { opacity:0 } to { opacity:1 } }
@media (prefers-reduced-motion: reduce) { .tour-card { animation:none; } }
.tfade-enter-active,.tfade-leave-active { transition:opacity .2s } .tfade-enter-from,.tfade-leave-to { opacity:0 }
@media (prefers-reduced-motion: reduce) { .tour-ring { animation:none; } .tour-card { transition:none; } .tour-progress i { transition:none; } }
</style>
<style>
/* The spotlight leaves a real hole, so the target needs no z-index lift.
   Lifting it above the overlay's stacking context used to hide the tour card. */
.tour-target { border-radius:12px; }
</style>



