/*
 * <cicd-animation>: a release on its way from a commit to monitoring, in the look of Vermicelli.
 * Used by About, the documentation (app and website) and the website's home page. No dependencies.
 *
 *   <script src="cicd-animation.js" defer></script>
 *   <cicd-animation version="1.4.2" lang="en"></cicd-animation>
 *
 * Attributes (all optional):
 *   version="1.4.2"        version shown in the animation
 *   service="Vermicelli"   name of the versioning service (up to about 11 characters)
 *   lang="en|es|ru"        language; without it the nearest lang attribute on the page is used
 *   controls="off"         hides the Pause and Restart buttons
 *
 * Colours and fonts are the design tokens of the page (static/css/tokens.css), so it follows the
 * light / dark switch by itself. data-theme="dark" on the element fixes its theme.
 */
(function () {
  'use strict';
  if (!window.customElements || customElements.get('cicd-animation')) return;

  var NS = 'http://www.w3.org/2000/svg';

  // Captions: one per frame, in the order of FRAMES.
  var TEXT = {
    en: {
      label: 'A release in four stages: commit, build and test with a version number from Vermicelli, deploy through the environments, and monitoring.',
      stages: [['Commit', 'Code pushed to Git'], ['Build and test', 'Build, tests, image tag'], ['Deploy', 'Rollout and verification'], ['Monitoring', 'Version and health, on a schedule']],
      envs: ['Dev', 'Test', 'Stage', 'Prod'],
      versioning: 'Versioning', pipeline: 'Pipeline', ask: 'version?', any: 'Version',
      tagged: 'Image tagged {v}', deployed: '{v} deployed', verified: '{v} verified', tracked: '{v} tracked in {s}', health: 'Health checks',
      pause: 'Pause', play: 'Play', restart: 'Restart',
      captions: ['A developer pushes code to Git', 'The pipeline starts automatically', 'The pipeline asks {s} for the next version', '{s} answers with {v}', 'The image is built, tested and tagged {v}', '{v} is ready to deploy', '{v} rolls out from Dev to Prod', '{v} is deployed, checks are running', '{v} is deployed and verified', '{s} tracks the running version', 'Health checks confirm the service is up', '{v} is live and healthy']
    },
    es: {
      label: 'Una versión en cuatro etapas: commit, build y pruebas con un número de versión de Vermicelli, despliegue por los entornos y monitorización.',
      stages: [['Commit', 'Código enviado a Git'], ['Build y pruebas', 'Build, pruebas, etiqueta'], ['Despliegue', 'Entrega y verificación'], ['Monitorización', 'Versión y salud, periódicamente']],
      envs: ['Dev', 'Test', 'Stage', 'Prod'],
      versioning: 'Versionado', pipeline: 'Pipeline', ask: '¿versión?', any: 'Versión',
      tagged: 'Imagen etiquetada {v}', deployed: '{v} desplegada', verified: '{v} verificada', tracked: '{v} seguida en {s}', health: 'Salud',
      pause: 'Pausa', play: 'Reproducir', restart: 'Reiniciar',
      captions: ['Alguien envía código a Git', 'El pipeline arranca solo', 'El pipeline pide a {s} la siguiente versión', '{s} responde con {v}', 'La imagen se construye, se prueba y se etiqueta {v}', '{v} está lista para desplegar', '{v} avanza de Dev a Prod', '{v} está desplegada, se está comprobando', '{v} está desplegada y verificada', '{s} sigue la versión en ejecución', 'Las comprobaciones confirman que el servicio funciona', '{v} está en marcha y sana']
    },
    ru: {
      label: 'Релиз в четыре этапа: коммит, сборка и тесты с номером версии от Vermicelli, деплой по окружениям и мониторинг.',
      stages: [['Коммит', 'Код отправлен в Git'], ['Сборка и тесты', 'Сборка, тесты, тег образа'], ['Деплой', 'Выкатка и проверка'], ['Мониторинг', 'Версия и здоровье по расписанию']],
      envs: ['Dev', 'Test', 'Stage', 'Prod'],
      versioning: 'Версионирование', pipeline: 'Пайплайн', ask: 'версия?', any: 'Версия',
      tagged: 'Образ с тегом {v}', deployed: '{v} выкачена', verified: '{v} проверена', tracked: '{v} видна в {s}', health: 'Проверки',
      pause: 'Пауза', play: 'Играть', restart: 'Сначала',
      captions: ['Разработчик отправляет код в Git', 'Пайплайн запускается сам', 'Пайплайн спрашивает у {s} следующую версию', '{s} отвечает: {v}', 'Образ собран, проверен и получил тег {v}', '{v} готова к деплою', '{v} идёт от Dev до Prod', '{v} выкачена, идут проверки', '{v} выкачена и проверена', '{s} следит за работающей версией', 'Проверки подтверждают, что сервис работает', '{v} работает, всё в порядке']
    }
  };

  // from stage, to stage, duration in ms, stage states (i idle, a active, d done), progress from, progress to
  var FRAMES = [
    [0, 0, 2000, 'aiii', 0, 1],
    [0, 1, 800, 'diii', 0, 0],
    [1, 1, 1800, 'daii', 0, .3],
    [1, 1, 1800, 'daii', .3, .6],
    [1, 1, 2400, 'daii', .6, 1],
    [1, 2, 900, 'ddii', 0, 0],
    [2, 2, 2600, 'ddai', 0, .6],
    [2, 2, 1800, 'ddai', .6, 1],
    [2, 3, 1800, 'dddi', 0, 0],
    [3, 3, 2200, 'ddda', 0, .4],
    [3, 3, 3000, 'ddda', .4, 1],
    [3, 3, 3000, 'dddd', 0, 0]
  ];
  var BOX = [[16, 60], [96, 158], [274, 134], [428, 118]];   // top and height of each card
  var ENV_X = [112, 192, 272, 352];
  var BARS = 10;

  // The platform's hairline icons (static/icons/hairline): branch, box, rocket, activity.
  var ICONS = [
    '<path d="M4.75 3.45 L4.75 12.54 M11.35 4.69 C11.35 9.65 8.05 12.54 4.75 12.54"/><g fill="currentColor" stroke="none"><circle class="mv pop" cx="4.75" cy="12.54" r="1.85"/><circle class="mv pop p2" cx="4.75" cy="3.45" r="1.85"/><circle class="mv pop p3" cx="11.35" cy="4.69" r="1.85"/></g>',
    '<g class="mv rock"><path d="M9.56 2.26 L12.43 3.96 C13.56 4.63 13.75 4.96 13.75 6.29 L13.75 9.70 C13.75 11.03 13.56 11.36 12.43 12.03 L9.56 13.73 C8.43 14.4 8.04 14.4 6.82 13.73 L3.68 12.03 C2.45 11.36 2.25 11.03 2.25 9.70 L2.25 6.29 C2.25 4.96 2.45 4.63 3.68 3.96 L6.82 2.26 C8.04 1.6 8.43 1.6 9.56 2.26 Z"/><path d="M2.48 4.87 L7.32 7.50 C7.89 7.81 8.57 7.81 9.09 7.50 L13.53 4.87 M8.25 7.73 L8.25 14.29"/></g>',
    '<g class="mv fly"><path d="M8.25 1.46 C10.52 3.11 11.38 6.00 10.79 10.13 A0.82 0.82 0 0 1 10.01 10.75 L6.29 10.75 A0.82 0.82 0 0 1 5.42 10.13 C4.77 6.00 5.72 3.11 8.25 1.46 Z"/><path d="M5.51 7.44 L3.46 9.30 A0.82 0.82 0 0 0 3.25 9.84 L3.25 11.57 L5.55 10.42 M10.71 7.44 L12.55 9.30 A0.82 0.82 0 0 1 12.75 9.84 L12.75 11.57 L10.67 10.42"/><circle cx="8.25" cy="5.79" r="1.44"/><path class="mv fire" d="M8.25 12.60 L8.25 14.26"/></g>',
    '<path class="mv beat" d="M1.76 8.25 L4.25 8.25 L6.12 3.67 L9.87 12.82 L11.74 8.25 L14.24 8.25"/>'
  ];
  var TAG = '<path d="M4.94 1.75 L6.37 1.75 C7.88 1.75 8.31 1.92 9.37 2.99 L11.76 5.38 C14.12 7.74 14.12 8.52 11.76 10.88 L10.88 11.76 C8.52 14.12 7.74 14.12 5.38 11.76 L2.99 9.37 C1.92 8.31 1.75 7.88 1.75 6.37 L1.75 4.94 C1.75 2.20 2.20 1.75 4.94 1.75 Z"/><circle cx="5.39" cy="5.39" r="1.27"/>';
  var CHECK = '<path d="M2.8 8.41 L4.95 10.56 C5.60 11.21 6.65 11.21 7.30 10.56 L13.2 4.67"/>';
  var REFRESH = '<path d="M14.25 7.98 A6.38 6.38 0 1 1 7.86 1.60 A6.93 6.93 0 0 1 12.65 3.65 L13.76 4.76 M14.25 1.60 L14.25 3.60 C14.25 4.51 13.51 5.25 12.60 5.25 L10.60 5.25"/>';
  var PAUSE = '<path d="M5.5 3.5 L5.5 12.5 M10.5 3.5 L10.5 12.5"/>';
  var PLAY = '<path d="M5 3.9 L5 12.1 A.7 .7 0 0 0 6.1 12.7 L12.2 8.6 A.7 .7 0 0 0 12.2 7.4 L6.1 3.3 A.7 .7 0 0 0 5 3.9 Z"/>';

  var CSS =
    ':host{display:block;max-width:460px;margin:0 auto}:host([hidden]){display:none}' +
    '.root{color:var(--ink,#272626);font-family:var(--font-sans,Outfit,system-ui,sans-serif);line-height:1.45;text-align:center}' +
    '.scene{display:block;width:100%;height:auto}' +
    'text{fill:var(--ink-muted,#6a7980);font-size:12.5px;dominant-baseline:central}' +
    '.title{fill:var(--ink,#272626);font-size:15px;font-weight:600}' +
    '.mono{font-family:var(--font-mono,"JetBrains Mono",monospace);font-size:11.5px;font-weight:600}' +
    '.icon{fill:none;stroke:currentColor;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}' +
    // The strand the release travels along, and the one that shows progress inside a card
    '.strand{fill:none;stroke:var(--ing-semolina,#e6d09a);stroke-width:4;stroke-linecap:round;stroke-linejoin:round}' +
    '.cooked{stroke:var(--ing-spinach,#4f8a4b)}' +
    '.bar{fill:none;stroke:var(--ing-semolina,#e6d09a);stroke-width:2.5;stroke-linecap:round;stroke-linejoin:round;display:none}' +
    '.bar.full{stroke:var(--brand,#f5a23d)}.a .bar{display:inline}' +
    '.card,.pill{fill:var(--surface,#fff);stroke:var(--line,#e4e9eb)}' +
    '.panel{fill:var(--surface-sunken,#f5f7f7);stroke:var(--line,#e4e9eb)}' +
    '.tile{fill:var(--surface-muted,#eff2f3)}.glyph{color:var(--ink-muted,#6a7980)}' +
    '.stop{fill:var(--surface,#fff);stroke:var(--line-strong,#d2d9dc);stroke-width:2}' +
    '.a .card{stroke:var(--brand,#f5a23d);stroke-width:1.5}.a .tile{fill:var(--brand-soft,#fbf1e3)}.a .glyph{color:var(--brand-ink,#9a5c14)}.a .stop{stroke:var(--brand,#f5a23d)}' +
    '.d .tile{fill:var(--success-soft,#edf3e7)}.d .glyph{color:var(--success,#3f7a3b)}.d .stop{fill:var(--ing-spinach,#4f8a4b);stroke:var(--ing-spinach,#4f8a4b)}' +
    '.pill.lit{fill:var(--brand-soft,#fbf1e3);stroke:var(--brand,#f5a23d)}.lit+text{fill:var(--brand-ink,#9a5c14);font-weight:600}' +
    '.wire{fill:none;stroke:var(--ing-semolina,#e6d09a);stroke-width:2;stroke-linecap:round}' +
    '.answer{fill:var(--brand-ink,#9a5c14)}.packet{fill:var(--brand,#f5a23d)}' +
    '.mark circle{fill:none;stroke:var(--line-strong,#d2d9dc);stroke-width:1.5}.mark .icon{display:none;stroke-width:2.2}' +
    '.mark.ok{color:var(--success,#3f7a3b)}.mark.ok circle{fill:var(--success-soft,#edf3e7);stroke:currentColor}.mark.ok .icon{display:inline}' +
    '.mark.ok+text{fill:var(--ink-body,#3b4a52)}' +
    '.track{stroke:var(--line-strong,#d2d9dc);stroke-width:1.5}' +
    '.env{fill:var(--surface,#fff);stroke-width:2;transition:fill .25s}' +
    '.uptime{fill:var(--chart-none,#e5e0d3);transition:fill .25s}.uptime.ok{fill:var(--ing-spinach,#4f8a4b)}' +
    '.code{fill:var(--success,#3f7a3b)}' +
    '.token{color:var(--brand,#f5a23d)}.token.done{color:var(--ing-spinach,#4f8a4b)}' +
    '.token .core{fill:currentColor;stroke:var(--surface,#fff);stroke-width:2.5}.token .halo{fill:currentColor;opacity:0}' +
    '.cap{min-height:2.9em;margin:4px 0 8px;color:var(--ink-body,#3b4a52);font-size:16px}' +
    '.btns{display:flex;gap:8px;justify-content:center}:host([controls="off"]) .btns{display:none}' +
    'button{display:inline-flex;align-items:center;gap:8px;height:var(--control-sm,32px);padding:0 12px;border:1px solid var(--line-control,#8a989f);border-radius:var(--radius-sm,6px);background:var(--surface,#fff);color:var(--ink,#272626);font:600 13px/20px var(--font-sans,Outfit,system-ui,sans-serif);cursor:pointer;transition:background-color .15s ease}' +
    'button:hover{background:var(--surface-muted,#eff2f3)}button:focus-visible{outline:2px solid var(--focus,#b8741f);outline-offset:2px}' +
    '.mv{transform-box:fill-box;transform-origin:center}' +
    '.a .pop{animation:pop 1.5s ease-in-out infinite}.a .p2{animation-delay:.25s}.a .p3{animation-delay:.5s}' +
    '.a .rock{animation:rock .8s ease-in-out infinite alternate}' +
    '.a .fly{animation:fly .6s ease-in-out infinite alternate}.a .fire{animation:fire .25s linear infinite alternate}' +
    '.a .beat{stroke-dasharray:24 40;animation:beat 2.4s linear infinite}' +
    '.halo{animation:halo 2s ease-out infinite}' +
    '.hold .mv{animation-play-state:paused}' +
    '@keyframes pop{0%,60%,100%{transform:scale(1)}25%{transform:scale(1.4)}}' +
    '@keyframes rock{from{transform:rotate(-7deg)}to{transform:rotate(7deg)}}' +
    '@keyframes fly{from{transform:translateY(.8px)}to{transform:translateY(-1.2px)}}' +
    '@keyframes fire{from{opacity:1}to{opacity:.2}}' +
    '@keyframes beat{from{stroke-dashoffset:64}to{stroke-dashoffset:0}}' +
    '@keyframes halo{0%{opacity:.45;transform:scale(1)}70%,100%{opacity:0;transform:scale(2)}}' +
    '@media (prefers-reduced-motion:reduce){.mv{animation:none!important}.a .beat{stroke-dasharray:none}}';

  function strandX(y) { return 40 + 3.5 * Math.sin((y - BOX[0][0]) / 7); }
  function wave(from, to, at) {
    var d = '';
    for (var p = from; p <= to; p += 2) d += (d ? 'L' : 'M') + at(p);
    return d;
  }
  function upright(y) { return strandX(y).toFixed(1) + ' ' + y; }
  function level(y) { return function (x) { return x + ' ' + (y + 1.6 * Math.sin(x / 4)).toFixed(1); }; }
  function stopY(stage) { return BOX[stage][0] + 30; }

  function build(host) {
    var near = host.closest('[lang]');
    var T = TEXT[((near && near.getAttribute('lang')) || 'en').slice(0, 2)] || TEXT.en;
    var V = host.getAttribute('version') || '1.4.2';
    var S = host.getAttribute('service') || 'Vermicelli';
    function say(s, version) { return s.replace('{v}', version || V).replace('{s}', S); }

    var root = host.shadowRoot || host.attachShadow({ mode: 'open' });
    var route = wave(stopY(0), stopY(3), upright);
    root.innerHTML = '<style>' + CSS + '</style><div class="root">' +
      '<svg class="scene" viewBox="0 0 400 560" role="img"><defs><clipPath id="trail"><rect x="20" y="0" width="40" height="0"/></clipPath></defs>' +
      '<path class="strand" d="' + route + '"/><path class="strand cooked" clip-path="url(#trail)" d="' + route + '"/>' +
      '<g class="cards"></g><g class="token"><circle class="mv halo" r="10"/><circle class="core" r="10"/></g></svg>' +
      '<p class="cap"></p><div class="btns"><button type="button" class="pp"></button><button type="button" class="rs"></button></div></div>';

    var $ = function (s) { return root.querySelector(s); };
    var svg = $('.scene'), token = $('.token'), trail = $('#trail rect'), cap = $('.cap'), pp = $('.pp'), rs = $('.rs');
    svg.setAttribute('aria-label', T.label);

    function el(parent, name, attrs) {
      var e = document.createElementNS(NS, name);
      for (var key in attrs) e.setAttribute(key, attrs[key]);
      parent.appendChild(e);
      return e;
    }
    function text(parent, x, y, cls, s, anchor) {
      var e = el(parent, 'text', { x: x, y: y, 'class': cls, 'text-anchor': anchor || 'start' });
      e.textContent = s;
      return e;
    }
    function icon(parent, x, y, scale, markup, cls) {
      var e = el(parent, 'g', { 'class': 'icon ' + (cls || ''), transform: 'translate(' + x + ' ' + y + ') scale(' + scale + ')' });
      e.innerHTML = markup;
      return e;
    }
    function mark(parent, x, y, r) {
      var e = el(parent, 'g', { 'class': 'mark' });
      el(e, 'circle', { cx: x, cy: y, r: r });
      icon(e, x - r * .62, y - r * .62, r * .0775, CHECK);
      return e;
    }
    function row(parent, x, y) { return { mark: mark(parent, x, y, 7), text: text(parent, x + 14, y, '', '') }; }
    function setRow(r, s, ok) { r.text.textContent = s; r.mark.classList.toggle('ok', ok); }

    var cards = BOX.map(function (box, i) {
      var y = box[0], h = box[1], c = {};
      var g = c.g = el($('.cards'), 'g', {});
      el(g, 'circle', { 'class': 'stop', cx: strandX(y + 30), cy: y + 30, r: 6 });
      el(g, 'rect', { 'class': 'card', x: 76, y: y, width: 308, height: h, rx: 14 });
      el(g, 'rect', { 'class': 'tile', x: 88, y: y + 12, width: 36, height: 36, rx: 10 });
      icon(g, 95, y + 19, 1.375, ICONS[i], 'glyph');
      text(g, 136, y + 21, 'title', T.stages[i][0]);
      c.sub = text(g, 136, y + 40, '', T.stages[i][1]);
      c.mark = mark(g, 360, y + 30, 9);

      if (i === 1) {
        el(g, 'rect', { 'class': 'panel', x: 88, y: y + 58, width: 284, height: 84, rx: 10 });
        icon(g, 98, y + 65, .9, TAG, 'glyph');
        text(g, 118, y + 73, '', T.versioning);
        c.asks = el(g, 'rect', { 'class': 'pill', x: 98, y: y + 90, width: 80, height: 40, rx: 8 });
        text(g, 138, y + 110, '', T.pipeline, 'middle');
        c.answers = el(g, 'rect', { 'class': 'pill', x: 276, y: y + 90, width: 86, height: 40, rx: 8 });
        text(g, 319, y + 110, '', S, 'middle');
        el(g, 'path', { 'class': 'wire', d: wave(184, 270, level(y + 118)) });
        c.answer = text(g, 227, y + 101, 'mono answer', '', 'middle');
        c.packet = el(g, 'circle', { 'class': 'packet', cy: y + 118, r: 5 });
      }
      if (i === 2) {
        el(g, 'line', { 'class': 'track', x1: ENV_X[0], x2: ENV_X[3], y1: y + 66, y2: y + 66 });
        c.envs = ['development', 'testing', 'staging', 'production'].map(function (name, j) {
          var dot = el(g, 'circle', { 'class': 'env', cx: ENV_X[j], cy: y + 66, r: 6 });
          dot.style.stroke = 'var(--env-' + name + ',#6a7980)';
          text(g, ENV_X[j], y + 83, '', T.envs[j], 'middle');
          return dot;
        });
        c.first = row(g, 99, y + 106); c.second = row(g, 239, y + 106);
      }
      if (i === 3) {
        c.first = row(g, 99, y + 66); c.second = row(g, 99, y + 90);
        c.bars = [];
        for (var j = 0; j < BARS; j++) c.bars.push(el(g, 'rect', { 'class': 'uptime', x: 236 + 8 * j, y: y + 83, width: 5, height: 14, rx: 2.5 }));
        c.code = text(g, 372, y + 90, 'mono code', '', 'end');
      }

      var line = wave(92, 368, level(y + h - 7));
      el(g, 'path', { 'class': 'bar', d: line });
      c.done = el(el(g, 'clipPath', { id: 'bar' + i }), 'rect', { x: 88, y: y + h - 14, width: 0, height: 14 });
      el(g, 'path', { 'class': 'bar full', 'clip-path': 'url(#bar' + i + ')', d: line });
      return c;
    });

    var k = 0, t = 0, last = 0, raf = 0, wanted = true, visible = false;

    function draw() {
      var f = FRAMES[k], p = Math.min(t / f[2], 1);
      var ease = p < .5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
      var y = stopY(f[0]) + (stopY(f[1]) - stopY(f[0])) * ease;
      token.setAttribute('transform', 'translate(' + strandX(y).toFixed(2) + ' ' + y.toFixed(2) + ')');
      token.classList.toggle('done', k === FRAMES.length - 1);
      trail.setAttribute('height', y);
      var version = k >= 4 ? V : T.any;

      cards.forEach(function (c, i) {
        var state = f[3][i];
        if (c.state !== state) { c.state = state; c.g.setAttribute('class', state); }
        c.mark.style.display = state === 'd' ? '' : 'none';
        c.mark.classList.toggle('ok', state === 'd');
        c.done.setAttribute('width', 284 * (f[4] + (f[5] - f[4]) * p));
      });

      var b = cards[1], ask = k === 2, reply = k === 3;
      b.sub.textContent = k >= 4 ? say(T.tagged) : T.stages[1][1];
      b.asks.classList.toggle('lit', k >= 2);
      b.answers.classList.toggle('lit', ask || reply);
      b.answer.textContent = k < 2 ? '' : ask ? T.ask : V;
      b.packet.style.display = ask || reply ? '' : 'none';
      b.packet.setAttribute('cx', ask ? 184 + 86 * ease : 270 - 86 * ease);

      var d = cards[2], reached = k > 6 ? 4 : k === 6 ? Math.min(4, Math.floor(p * 4.4)) : 0;
      d.envs.forEach(function (dot, j) { dot.style.fill = j < reached ? dot.style.stroke : ''; });
      setRow(d.first, say(T.deployed, version), k >= 7);
      setRow(d.second, say(T.verified, version), k >= 8);

      var m = cards[3], up = k > 10 ? BARS : k === 10 ? Math.min(BARS, Math.floor(p * (BARS + 1))) : 0;
      setRow(m.first, say(T.tracked, version), k >= 10);
      setRow(m.second, T.health, k >= 11);
      m.bars.forEach(function (bar, j) { bar.classList.toggle('ok', j < up); });
      m.code.textContent = up ? '200 OK' : '';

      var caption = say(T.captions[k]);
      if (cap.textContent !== caption) cap.textContent = caption;
    }

    function tick(now) {
      t += Math.max(0, Math.min(now - last, 100)); last = now;
      if (t >= FRAMES[k][2]) { t = 0; k = (k + 1) % FRAMES.length; }
      draw();
      raf = requestAnimationFrame(tick);
    }
    function label(button, glyph, s) {
      button.innerHTML = '<svg class="icon" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">' + glyph + '</svg>';
      button.appendChild(document.createTextNode(s));
    }
    // Runs only while the visitor wants it to play and it is on screen.
    function sync() {
      var run = wanted && visible;
      svg.classList.toggle('hold', !run);
      if (run && !raf) { last = performance.now(); raf = requestAnimationFrame(tick); }
      if (!run && raf) { cancelAnimationFrame(raf); raf = 0; }
    }
    function play(on) {
      wanted = on;
      label(pp, on ? PAUSE : PLAY, on ? T.pause : T.play);
      sync();
    }
    label(rs, REFRESH, T.restart);
    pp.onclick = function () { play(!wanted); };
    rs.onclick = function () { k = 0; t = 0; draw(); play(true); };

    var still = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (still) k = FRAMES.length - 1;
    draw();

    var watcher = null;
    if ('IntersectionObserver' in window) {
      watcher = new IntersectionObserver(function (entries) { visible = entries[entries.length - 1].isIntersecting; sync(); }, { threshold: .15 });
      watcher.observe(host);
    } else visible = true;
    play(!still);

    return function () { if (watcher) watcher.disconnect(); visible = false; sync(); };
  }

  customElements.define('cicd-animation', class extends HTMLElement {
    connectedCallback() { this._stop = build(this); }
    disconnectedCallback() { if (this._stop) this._stop(); this._stop = null; }
  });
})();
