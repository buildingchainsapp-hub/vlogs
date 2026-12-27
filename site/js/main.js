// The site: an opening, one album for each person, and their videos, for watching only.
import { $, h, wait, EASE, logo } from './ui.js';
import { emblem, bookCover, themeOf, emblemOf, themeCover } from './art.js';
import { intro } from './intro.js';
import { data } from './store.js';
import { journal } from './journal.js';

const MARK = 'JCxMB';
const view = $('view'), root = document.documentElement, [, , hue, strength, tint] = themeOf(data.theme);
root.dataset.mine = MARK; root.dataset.emblem = emblemOf(data.emblem);
root.style.setProperty('--h', hue); root.style.setProperty('--s', strength); root.style.setProperty('--tint', tint); root.style.setProperty('--photo', 'none,none');

let leave = null, busy = false;
// The page that held the keyboard's place is gone: the new one takes it, so Tab, the arrows and a screen reader go on from there.
const settle = el => { if (!document.activeElement || document.activeElement === document.body) { el.tabIndex = -1; el.focus({ preventScroll: true }); } };
const MOVES = {
  push: [[{ transform: 'translateX(100%)' }, { transform: 'none' }], [{ transform: 'none' }, { transform: 'translateX(-28%)' }]],
  pop: [[{ transform: 'translateX(-28%)' }, { transform: 'none' }], [{ transform: 'none' }, { transform: 'translateX(100%)' }]],
};
const show = async (screen, how) => {
  if (busy) return;
  busy = true;
  let el;
  try { el = await screen(); } catch (e) { busy = false; throw e; }
  leave?.(); leave = el.leave || null;
  const old = [...view.children];
  for (const o of old) o.inert = true;
  if (how === 'pop') view.prepend(el); else view.append(el);
  el.placed?.(); el.inert = true;
  const options = { duration: 400, easing: EASE, fill: 'both' }, run = [el.animate(MOVES[how][0], options), ...old.slice(-1).map(o => o.animate(MOVES[how][1], options))];
  run.forEach(a => a.pause());
  await Promise.race([new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))), wait(90)]);
  run.forEach(a => a.play());
  await run[0].finished.catch(() => {});
  old.forEach(o => o.remove()); run[0].cancel(); el.inert = false; busy = false;
  el.arrived?.(); settle(el);
};
const nav = { library: () => show(library, 'pop'), reading: true, remove: false };
const album = (p, date) => journal(nav, date, p.videos.map(v => ({ ...v, kind: 'video' })));
const many = (n, one) => (n ? `${n} ${one}${n === 1 ? '' : 's'}` : 'Nothing here yet');

const library = () => {
  const corner = h('span', { class: 'flybutton', art: emblem('rest') });
  const albums = h('div', { class: 'albums' }, ...data.people.map(p => h('button', { class: 'album', onclick: () => show(() => album(p), 'push') }, h('i', { class: 'cover', art: bookCover(p.mark, { ...themeCover(data), ...p.cover }) }), h('b', {}, p.name), h('small', {}, many(p.videos.length, 'video')))));
  const newest = data.people.flatMap(p => p.videos.map(v => v.date)).sort().at(-1), up = newest ? 'Newest: ' + new Date(newest + 'T12:00').toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' }) : '';
  const el = h('div', { class: 'screen library' }, h('header', {}, logo(() => {}), h('span', { class: 'gap' }), corner), albums, h('p', { class: 'quiet newest' }, up), h('p', { class: 'quiet about' }, h('a', { href: 'about.html' }, 'Privacy, contact and takedowns')));
  el.arrive = delay => [...el.children].slice(1).forEach((c, i) => c.animate([{ opacity: 0, transform: 'translate3d(0,14px,0)' }, { opacity: 1, transform: 'none' }], { duration: 420, delay: delay + i * 45, easing: 'cubic-bezier(.2,.7,.2,1)', fill: 'backwards' }));
  return el;
};

// A link such as #jake or #jake/2026-12-25 opens that album, or that day, right after the opening.
const asked = async () => {
  const [who, date] = decodeURIComponent(location.hash.slice(1)).split('/'), p = data.people.find(x => x.id === who);
  return p ? album(p, date) : library();
};
const opening = async () => {
  const { el, ready, play } = intro(MARK), next = asked().catch(library);
  await ready();
  view.replaceChildren(el);
  let under;
  await play(next.then(page => { under = page; under.inert = true; view.prepend(under); under.placed?.(); leave = under.leave || null; return under; }));
  under.inert = false; under.arrived?.(); settle(under);
};
opening();
