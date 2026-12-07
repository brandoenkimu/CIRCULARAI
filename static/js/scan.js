/* Camera scan: getUserMedia -> canvas (resized) -> POST /api/scan/ -> result card + occlusion heat map.
   The camera is only on while you are framing a shot: tap Open camera, tap Capture, and it switches off again. */
(() => {
  const video = $('#cam'),
    shot = $('#shot'),
    heat = $('#heat'),
    out = $('#out'),
    msg = $('#camMsg');
  let stream = null,
    facing = 'environment',
    last = null;
  const note = (t) => {
    msg.hidden = !t;
    msg.textContent = t || '';
  };
  const capTxt = $('#capTxt');
  let idle = null;
  const label = () => (capTxt.textContent = stream ? 'Capture and classify' : 'Open camera');
  function stop() {
    clearTimeout(idle);
    if (stream) stream.getTracks().forEach((t) => t.stop());
    stream = null;
    video.srcObject = null;
    label();
  }
  async function start() {
    stop();
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia)
      return note(
        'Camera not available in this browser. Use Upload photo instead (on a phone it opens the camera).',
      );
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: facing, width: { ideal: 1280 } },
        audio: false,
      });
      video.srcObject = stream;
      shot.hidden = heat.hidden = true;
      video.hidden = false;
      note('');
      label();
      idle = setTimeout(() => {
        stop();
        note('Camera switched off to save battery. Tap Open camera to scan.');
      }, 90000);
    } catch (e) {
      stream = null;
      label();
      note(
        'Camera blocked or unavailable (' +
          e.name +
          '). Allow camera access, or use Upload photo. Camera needs HTTPS or localhost.',
      );
    }
  }
  function frameToBlob(src, w, h) {
    note('');
    const s = Math.min(1, 640 / Math.max(w, h));
    shot.width = Math.round(w * s);
    shot.height = Math.round(h * s);
    shot.getContext('2d').drawImage(src, 0, 0, shot.width, shot.height);
    shot.hidden = false;
    video.hidden = true;
    return new Promise((r) => shot.toBlob(r, 'image/jpeg', 0.88));
  }
  async function classify(blob) {
    out.innerHTML = '<div class="skeleton" style="height:180px"></div>';
    $('#btnAgain').hidden = false;
    const fd = new FormData();
    fd.append('image', blob, 'scan.jpg');
    fd.append('kg', $('#kg').value || 1);
    fd.append('quality', $('#q').value / 100);
    let r, j;
    try {
      r = await fetch(window.SCAN_URL, {
        method: 'POST',
        body: fd,
        headers: { 'X-CSRFToken': window.CSRF },
        credentials: 'same-origin',
      });
      j = await r.json();
    } catch {
      out.innerHTML = '<div class="text-danger small">Network error. Try again.</div>';
      return;
    }
    if (!r.ok) {
      out.innerHTML = `<div class="text-danger small">${esc(j.error || 'Scan failed')}</div>`;
      CA.sound('error');
      return;
    }
    last = j;
    CA.sound('success');
    draw(j);
    drawHeat(j.heat);
  }
  function drawHeat(h) {
    heat.width = shot.width;
    heat.height = shot.height;
    const x = heat.getContext('2d'),
      n = h.length,
      cw = heat.width / n,
      ch = heat.height / n;
    x.clearRect(0, 0, heat.width, heat.height);
    h.forEach((row, r) =>
      row.forEach((v, c) => {
        x.fillStyle = `rgba(23,195,178,${(v * 0.55).toFixed(2)})`;
        x.fillRect(c * cw, r * ch, cw, ch);
      }),
    );
    heat.hidden = false;
  }
  function est(j) {
    const e = j.estimate;
    if (!e) return '';
    const kg = +$('#kg').value || 1,
      q = $('#q').value / 100,
      rec = kg * e.rate * q;
    return `<div class="row g-2 text-center my-3"><div class="col-4"><div class="kpi card p-2"><div class="v">${rec.toFixed(1)}</div><div class="xs text-secondary">kg recoverable</div></div></div><div class="col-4"><div class="kpi card p-2"><div class="v">${Math.round(rec * e.price)}</div><div class="xs text-secondary">KES value</div></div></div><div class="col-4"><div class="kpi card p-2"><div class="v">${(rec * e.co2).toFixed(1)}</div><div class="xs text-secondary">kg CO₂e avoided</div></div></div></div>`;
  }
  function draw(j) {
    const classes = Object.entries(j.probs).sort((a, b) => b[1] - a[1]);
    out.innerHTML = `<div class="cap mb-1">Prediction</div><div class="d-flex align-items-baseline gap-2"><div class="bignum text-capitalize" style="font-size:2.2rem">${esc(j.label)}</div><span class="badge badge-soft">${(j.confidence * 100).toFixed(0)}% confident</span></div>
  ${j.low_confidence ? '<div class="alert alert-warning py-2 small mt-2">Low confidence. Try better light, one item, plain background, or correct the label below.</div>' : ''}
  <div id="estBox">${est(j)}</div>
  ${classes.map(([k, v]) => `<div class="d-flex align-items-center gap-2 small mb-1"><span class="text-capitalize" style="width:84px">${esc(k)}</span><div class="progress flex-grow-1" style="height:6px"><div class="progress-bar" style="width:${(v * 100).toFixed(0)}%"></div></div><span class="text-secondary" style="width:38px">${(v * 100).toFixed(0)}%</span></div>`).join('')}
  <div class="xs text-secondary mt-2">Shaded squares on the photo are the regions that most influenced this answer (occlusion map).</div>
  <hr><div class="cap mb-2">Wrong? Tell the model what it is</div><div class="d-flex flex-wrap gap-1 mb-3">${classes.map(([k]) => `<button class="chipb" data-fb="${esc(k)}">${esc(k)}</button>`).join('')}</div>
  <a class="btn btn-accent w-100" href="${window.LISTING_URL}?scan=${j.scan_id}&material=${j.estimate ? j.estimate.material : ''}&kg=${$('#kg').value}">${ic('store')} List this on the marketplace</a>`;
  }
  ['kg', 'q'].forEach((id) =>
    $('#' + id).addEventListener('input', () => {
      $('#qv').textContent = $('#q').value + '%';
      if (last) $('#estBox').innerHTML = est(last);
    }),
  );
  document.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-fb]');
    if (!b || !last) return;
    const fd = new FormData();
    fd.append('label', b.dataset.fb);
    const r = await fetch(window.FEEDBACK_URL.replace('{id}', last.scan_id), {
      method: 'POST',
      body: fd,
      headers: { 'X-CSRFToken': window.CSRF },
    });
    CA.toast(
      r.ok ? 'Thanks, saved for the next training run' : 'Could not save',
      b.dataset.fb,
      r.ok ? 'ok' : 'warn',
    );
  });
  $('#btnCap').onclick = async () => {
    if (!stream) return start(); // camera is off: switch it on
    if (!video.videoWidth) return note('Camera not ready yet. Wait a second, or use Upload photo.');
    const blob = await frameToBlob(video, video.videoWidth, video.videoHeight);
    stop(); // photo taken: switch the camera off straight away
    classify(blob);
  };
  $('#btnFlip').onclick = () => {
    facing = facing === 'environment' ? 'user' : 'environment';
    start();
  };
  $('#btnAgain').onclick = () => {
    $('#btnAgain').hidden = true;
    last = null;
    out.innerHTML = '<div class="text-secondary small">Results appear here.</div>';
    start();
  };
  $('#file').onchange = async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    stop();
    const im = new Image();
    im.onload = async () => classify(await frameToBlob(im, im.naturalWidth, im.naturalHeight));
    im.src = URL.createObjectURL(f);
  };
  note('Camera is off. Tap Open camera, or use Upload photo.');
  label();
  addEventListener('pagehide', stop);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && stream) {
      stop();
      note('Camera switched off. Tap Open camera to scan.');
    }
  });
})();
