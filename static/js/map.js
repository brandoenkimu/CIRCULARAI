/* Map helpers (Leaflet + OpenStreetMap tiles; road geometry from the public OSRM demo server, falling back to straight lines).
   Production note: OSM tiles and the OSRM demo server have fair-use limits; switch to a paid tile/routing provider before heavy traffic. */
window.CAMap = (() => {
  const KENYA = [-0.55, 37.2];
  const init = (el, center, zoom = 11) => {
    const m = L.map(el, { zoomControl: true, scrollWheelZoom: true }).setView(
      center || KENYA,
      zoom,
    );
    const osm = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(m);
    /* if OSM refuses tiles (policy block / offline), switch once to CARTO's OSM-based basemap */
    let errs = 0,
      swapped = false;
    osm.on('tileerror', () => {
      if (++errs > 3 && !swapped) {
        swapped = true;
        m.removeLayer(osm);
        L.tileLayer('https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png', {
          maxZoom: 19,
          subdomains: 'abcd',
          attribution: '&copy; OpenStreetMap contributors &copy; CARTO',
        }).addTo(m);
      }
    });
    setTimeout(() => m.invalidateSize(), 150);
    return m;
  };
  const pin = (color, text = '', size = 28) =>
    L.divIcon({
      className: 'ca-pin',
      iconSize: [size, size],
      iconAnchor: [size / 2, size / 2],
      html: `<span style="background:${color};width:${size}px;height:${size}px">${text}</span>`,
    });
  const marker = (m, lat, lon, color, text, tip) => {
    const k = L.marker([lat, lon], { icon: pin(color, text) }).addTo(m);
    if (tip) k.bindTooltip(tip, { direction: 'top' });
    return k;
  };
  /* road route through [[lat,lon],...]; resolves {coords:[[lat,lon]...], km, minutes, road:boolean} */
  const road = async (pts) => {
    const straight = () => ({
      coords: pts,
      km: pts.slice(1).reduce((s, p, i) => s + hav(pts[i], p), 0),
      minutes: null,
      road: false,
    });
    if (pts.length < 2) return straight();
    try {
      const q = pts.map((p) => p[1] + ',' + p[0]).join(';');
      const r = await fetch(
        `https://router.project-osrm.org/route/v1/driving/${q}?overview=full&geometries=geojson`,
        { signal: AbortSignal.timeout(8000) },
      );
      const j = await r.json();
      if (j.code !== 'Ok') return straight();
      const rt = j.routes[0];
      return {
        coords: rt.geometry.coordinates.map((c) => [c[1], c[0]]),
        km: rt.distance / 1000,
        minutes: rt.duration / 60,
        road: true,
      };
    } catch {
      return straight();
    }
  };
  const hav = (a, b) => {
    const p = Math.PI / 180,
      d =
        Math.sin(((b[0] - a[0]) * p) / 2) ** 2 +
        Math.cos(a[0] * p) * Math.cos(b[0] * p) * Math.sin(((b[1] - a[1]) * p) / 2) ** 2;
    return 12742 * Math.asin(Math.sqrt(d));
  };
  /* click-to-pick + "use my location" for forms: writes to the given lat/lon inputs */
  const picker = (el, latIn, lonIn, start, onPick) => {
    const m = init(el, start || KENYA, start ? 14 : 10);
    let k = null;
    const set = (la, lo, fly) => {
      if (k) k.setLatLng([la, lo]);
      else k = marker(m, la, lo, 'var(--a1)', '', 'Your location');
      latIn.value = la.toFixed(6);
      lonIn.value = lo.toFixed(6);
      if (fly) m.setView([la, lo], 15);
      onPick && onPick(la, lo);
    };
    if (start) set(start[0], start[1]);
    m.on('click', (e) => set(e.latlng.lat, e.latlng.lng));
    return {
      map: m,
      set,
      locate: () =>
        new Promise((res, rej) =>
          navigator.geolocation
            ? navigator.geolocation.getCurrentPosition(
                (p) => {
                  set(p.coords.latitude, p.coords.longitude, true);
                  res();
                },
                rej,
                { enableHighAccuracy: true, timeout: 10000 },
              )
            : rej(new Error('no geolocation')),
        ),
    };
  };
  return { init, pin, marker, road, picker, hav, KENYA };
})();
