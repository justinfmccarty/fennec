/* FENNEC web app. Plain JavaScript, no libraries; charts are drawn as SVG. */
"use strict";

const $ = (id) => document.getElementById(id);
const S = { options: null, weather: {}, variants: [], last: null, lastReq: null };
const MONTHS = ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"];
const END_USES = [   // electricity end uses: key, label, colour
  ["heat", "Heating", "var(--heat)"], ["cool", "Cooling", "var(--cool)"], ["dhw", "Hot water", "#7a0008"],
  ["fans", "Fans", "#4d4d4d"], ["pumps", "Pumps", "#8c8c8c"], ["aux", "Auxiliary", "#b3b3b3"],
  ["light", "Lighting", "#d9d9d9"], ["equip", "Equipment", "#000"],
];
const PCT = ["wwr_N", "wwr_E", "wwr_S", "wwr_W", "heat_recovery", "minimum_flow_fraction"];
const fmt = (v, d = 0) => (v === null || v === undefined || Number.isNaN(v)) ? "–" :
  Number(v).toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d }).replace(/,/g, " ");
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function api(path, body, raw = false) {
  const init = body === undefined ? {} : body instanceof FormData ? { method: "POST", body } :
    { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, init);
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`;
    try { const j = await r.json(); msg = Array.isArray(j.detail) ? j.detail.map((d) => d.msg ? `${d.loc.slice(1).join(".")}: ${d.msg}` : d).join("\n") : j.detail; } catch (e) { /* keep status */ }
    throw new Error(msg);
  }
  return raw ? r : r.json();
}

/* ---------------- setup ---------------- */
async function init() {
  const o = S.options = await api("api/options");
  $("version").textContent = o.version;
  o.weather.forEach(addWeather);
  for (const lib of Object.keys(o.libraries)) $("library").add(new Option(lib, lib));
  for (const [k, p] of Object.entries(o.envelope_presets)) $("preset").add(new Option(p.label, k));
  $("preset").add(new Option("Custom", "custom"));
  const d = o.defaults;
  for (const k of ["length_m", "width_m", "floors", "floor_height_m", "rotation_deg", "perimeter_depth_m", "shading_factor", "u_wall", "u_roof",
    "u_floor", "u_window", "g_window", "infiltration_ach", "supply_airflow_m3_h_m2"]) $(k).value = d[k];
  for (const f of ["N", "E", "S", "W"]) $(`wwr_${f}`).value = Math.round(d.wwr[f] * 100);
  $("heat_recovery").value = Math.round(d.heat_recovery * 100);
  $("minimum_flow_fraction").value = Math.round(d.minimum_flow_fraction * 100);
  for (const k of ["ground", "zoning", "mass", "heating", "emitters", "cooling", "air_system"]) $(k).value = d[k];
  $("blinds").checked = d.blinds; $("dhw").checked = d.dhw;
  for (const [k, v] of Object.entries({ weekday_start: 7, weekday_end: 19, saturday_start: 8, saturday_end: 14 })) $(k).value = v;
  $("preset").value = "new_build";
  $("library").value = d.library; fillUseTypes(d.use_type);
  if (o.default_weather) $("weather").value = o.default_weather;
  pickWeather();
  if (S.weather[$("weather").value] && S.weather[$("weather").value].subdivision) $("subdivision").value = S.weather[$("weather").value].subdivision;
  toggles(); sketch(); method();
  await loadProfile();
}

function addWeather(w) {
  S.weather[w.id] = w;
  const label = `${w.city}${w.country && !w.city.endsWith(")") ? " (" + w.country + ")" : ""} — ${w.source}`;
  const opt = new Option(label, w.id);
  $("weather").add(opt);
  return opt;
}

function pickWeather() {
  const w = S.weather[$("weather").value];
  if (!w) return;
  $("latitude").value = w.latitude; $("longitude").value = w.longitude;
  if (w.country) $("country").value = w.country;
  else if (!$("country").value) $("country").placeholder = "?";
  $("weather-info").textContent = `${w.city}: ${fmt(w.latitude, 2)}°, ${fmt(w.longitude, 2)}°, ${fmt(w.elevation_m)} m · ` +
    `mean ${fmt(w.mean_C, 1)} °C, min ${fmt(w.min_C, 1)} °C, max ${fmt(w.max_C, 1)} °C` +
    (w.country ? "" : ` · country "${w.country_raw}" not recognised: enter the ISO code (sets the holiday calendar)`);
}

function fillUseTypes(select) {
  const sel = $("use_type"); sel.innerHTML = "";
  for (const t of S.options.libraries[$("library").value]) sel.add(new Option(t, t));
  if (select && [...sel.options].some((o) => o.value === select)) sel.value = select;
}

async function loadProfile() {
  try {
    const p = await api(`api/profile/${encodeURIComponent($("library").value)}/${encodeURIComponent($("use_type").value)}`);
    $("heating_C").value = p.setpoints.heating_C; $("cooling_C").value = p.setpoints.cooling_C;
    $("ventilation_m3_h_m2").placeholder = fmt(p.ventilation_m3_h_m2, 2);
    $("ventilation_m3_h_m2").value = "";
    const occ = p.schedules.heating.weekday; const on = occ.map((v, i) => v > 0 ? i : null).filter((v) => v !== null);
    const hrs = on.length ? `HVAC Mon–Fri ${on[0]}:00–${on[on.length - 1] + 1}:00` : "no HVAC hours on weekdays";
    $("profile-info").innerHTML = `${fmt(p.occupant_density_m2_per_person, 1)} m²/person · lighting ${fmt(p.lighting_W_m2, 1)} W/m² · ` +
      `equipment ${fmt(p.equipment_W_m2, 1)} W/m² · outdoor air ${fmt(p.ventilation_m3_h_m2, 2)} m³/h·m² · hot water ` +
      `${fmt(p.dhw_L_per_person_day, 1)} L/person·day · ${hrs} · setback ${p.setpoints.heating_setback_C}/${p.setpoints.cooling_setback_C} °C` +
      `<br><span class="small">${esc(p.source)}</span>`;
  } catch (e) { $("profile-info").textContent = e.message; }
}

function toggles() {
  const own = $("own_hours").checked;
  document.querySelectorAll(".hrs").forEach((el) => el.classList.toggle("hidden", !own));
  $("saturday_start").disabled = $("saturday_end").disabled = !$("saturday").checked;
  const allAir = $("air_system").value === "all_air";
  document.querySelectorAll(".allair").forEach((el) => el.classList.toggle("hidden", !allAir));
  $("emitters").disabled = allAir;
  document.querySelectorAll(".depth").forEach((el) => el.classList.toggle("hidden", $("zoning").value !== "perimeter_core"));
}

/* plan sketch: box, north arrow, glazing per facade */
function sketch() {
  const L = +$("length_m").value || 1, W = +$("width_m").value || 1, rot = +$("rotation_deg").value || 0;
  const s = 130 / Math.max(L, W), w = L * s, h = W * s;
  const wwr = Object.fromEntries(["N", "E", "S", "W"].map((f) => [f, Math.min(0.9, (+$(`wwr_${f}`).value || 0) / 100)]));
  const glaze = [ // facade, x1,y1,x2,y2 (plan, north up before rotation)
    ["N", -w / 2, -h / 2, w / 2, -h / 2], ["S", -w / 2, h / 2, w / 2, h / 2],
    ["E", w / 2, -h / 2, w / 2, h / 2], ["W", -w / 2, -h / 2, -w / 2, h / 2]];
  let g = "";
  for (const [f, x1, y1, x2, y2] of glaze) {
    const r = wwr[f], cx = (x1 + x2) / 2, cy = (y1 + y2) / 2;
    g += `<line x1="${cx + (x1 - cx) * r}" y1="${cy + (y1 - cy) * r}" x2="${cx + (x2 - cx) * r}" y2="${cy + (y2 - cy) * r}" stroke="var(--red)" stroke-width="3.5"/>`;
    const lx = cx + Math.sign(cx) * 17, ly = cy + Math.sign(cy) * 9 + 2.5;
    g += `<text x="${lx}" y="${ly}" text-anchor="middle" transform="rotate(${-rot} ${lx} ${ly - 4})" font-size="7">${f} ${Math.round(r * 100)}%</text>`;
  }
  const area = L * W * (+$("floors").value || 1);
  const d = ($("zoning").value === "perimeter_core" ? (+$("perimeter_depth_m").value || 0) : 0) * s;
  if (d > 0 && w > 2 * d && h > 2 * d) {
    const c = [[-w / 2 + d, -h / 2 + d], [w / 2 - d, -h / 2 + d], [w / 2 - d, h / 2 - d], [-w / 2 + d, h / 2 - d]];
    const o = [[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]];
    g += `<rect x="${c[0][0]}" y="${c[0][1]}" width="${w - 2 * d}" height="${h - 2 * d}" fill="#fff" stroke="#000" stroke-width="0.8"/>`;
    for (let i = 0; i < 4; i++) g += `<line x1="${o[i][0]}" y1="${o[i][1]}" x2="${c[i][0]}" y2="${c[i][1]}" stroke="#000" stroke-width="0.8"/>`;
  }
  $("sketch").innerHTML = `<svg viewBox="-120 -62 240 124" role="img" aria-label="Plan of the box">
    <g transform="rotate(${rot})"><rect x="${-w / 2}" y="${-h / 2}" width="${w}" height="${h}" fill="var(--grey-1)" stroke="#000" stroke-width="1.5"/>${g}</g>
    <g transform="translate(108 -42)"><line x1="0" y1="9" x2="0" y2="-8" stroke="#000" stroke-width="1"/><path d="M-3 -3 L0 -10 L3 -3 Z"/><text x="0" y="17" text-anchor="middle" font-size="7" font-weight="700">N</text></g>
    <text x="-116" y="59" font-size="6.5" fill="var(--grey-3)">${fmt(L, 1)} × ${fmt(W, 1)} m · ${$("floors").value} floors · ${fmt(area)} m²</text></svg>`;
}

function collect() {
  const num = (id) => $(id).value === "" ? null : Number($(id).value);
  const box = {
    name: $("name").value || "Variant", latitude: num("latitude"), longitude: num("longitude"),
    country: $("country").value.trim().toUpperCase(), subdivision: $("subdivision").value.trim() || null,
    length_m: num("length_m"), width_m: num("width_m"), floors: num("floors"), floor_height_m: num("floor_height_m"),
    rotation_deg: num("rotation_deg"), shading_factor: num("shading_factor"), blinds: $("blinds").checked,
    zoning: $("zoning").value, perimeter_depth_m: num("perimeter_depth_m"),
    wwr: Object.fromEntries(["N", "E", "S", "W"].map((f) => [f, num(`wwr_${f}`) / 100])),
    ground: $("ground").value, u_wall: num("u_wall"), u_roof: num("u_roof"), u_floor: num("u_floor"),
    u_window: num("u_window"), g_window: num("g_window"), mass: $("mass").value, infiltration_ach: num("infiltration_ach"),
    library: $("library").value, use_type: $("use_type").value, heating_C: num("heating_C"), cooling_C: num("cooling_C"),
    heating: $("heating").value, emitters: $("emitters").value, cooling: $("cooling").value, air_system: $("air_system").value,
    ventilation_m3_h_m2: num("ventilation_m3_h_m2"), heat_recovery: num("heat_recovery") / 100,
    supply_airflow_m3_h_m2: num("supply_airflow_m3_h_m2"), minimum_flow_fraction: num("minimum_flow_fraction") / 100,
    dhw: $("dhw").checked,
  };
  if ($("own_hours").checked) {
    box.hours = { weekday_start: num("weekday_start"), weekday_end: num("weekday_end"), saturday: $("saturday").checked,
      saturday_start: num("saturday_start"), saturday_end: num("saturday_end"), sunday: $("sunday").checked };
  }
  return { weather_id: $("weather").value, box };
}

async function run(ev) {
  ev.preventDefault();
  const req = collect();
  $("run").disabled = true; $("run").textContent = "Running…"; $("error").classList.add("hidden");
  try {
    const r = await api("api/run", req);
    S.last = r; S.lastReq = req;
    render(r, req);
    const top = $("outputs").getBoundingClientRect().top;
    if (top < 0 || top > window.innerHeight * 0.5) window.scrollTo({ top: window.scrollY + top - 8, behavior: "smooth" });
  } catch (e) {
    $("error").textContent = e.message; $("error").classList.remove("hidden");
  } finally { $("run").disabled = false; $("run").textContent = "Run"; }
}

/* ---------------- charts ---------------- */
function niceMax(v) {
  if (v <= 0) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v))), m = v / p;
  return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * p;
}

function monthlyNeeds(r) {   // mirrored bars: heating up, cooling down (kWh/m2)
  const a = r.floor_area_m2, H = r.monthly.Q_H_sys_kWh.map((v) => v / a), C = r.monthly.Q_C_sys_kWh.map((v) => v / a);
  const top = niceMax(Math.max(...H, ...C, 0.1)), W = 420, Hh = 220, pad = 34, mid = Hh / 2, bw = (W - pad) / 12;
  const y = (v) => (v / top) * (mid - 12);
  let g = `<line x1="${pad}" y1="${mid}" x2="${W}" y2="${mid}" stroke="#000"/>`;
  for (const t of [top, top / 2]) {
    g += `<line class="tick" x1="${pad}" x2="${W}" y1="${mid - y(t)}" y2="${mid - y(t)}" stroke="var(--grey-2)"/><text x="${pad - 4}" y="${mid - y(t) + 4}" text-anchor="end" class="muted">${fmt(t, t < 10 ? 1 : 0)}</text>`;
    g += `<line class="tick" x1="${pad}" x2="${W}" y1="${mid + y(t)}" y2="${mid + y(t)}" stroke="var(--grey-2)"/><text x="${pad - 4}" y="${mid + y(t) + 4}" text-anchor="end" class="muted">${fmt(t, t < 10 ? 1 : 0)}</text>`;
  }
  for (let i = 0; i < 12; i++) {
    const x = pad + i * bw + bw * 0.15, bwi = bw * 0.7;
    g += `<rect x="${x}" y="${mid - y(H[i])}" width="${bwi}" height="${y(H[i])}" fill="var(--heat)"><title>${MONTHS[i]} heating ${fmt(H[i], 1)} kWh/m²</title></rect>`;
    g += `<rect x="${x}" y="${mid}" width="${bwi}" height="${y(C[i])}" fill="var(--cool)"><title>cooling ${fmt(C[i], 1)} kWh/m²</title></rect>`;
    g += `<text x="${x + bwi / 2}" y="${Hh}" text-anchor="middle">${MONTHS[i]}</text>`;
  }
  return `<svg viewBox="0 -16 ${W} ${Hh + 22}">${g}<text x="0" y="-6" class="muted">kWh/m²</text><text x="${W}" y="-6" text-anchor="end"><tspan fill="var(--heat)" font-weight="700">heating ↑</tspan>  <tspan fill="var(--cool)" font-weight="700">cooling ↓</tspan></text></svg>`;
}

function monthlyElectricity(r) {
  const a = r.floor_area_m2, W = 420, Hh = 220, pad = 34, bw = (W - pad) / 12;
  const series = END_USES.filter(([k]) => r.monthly[`E_${k}_kWh`] && r.monthly[`E_${k}_kWh`].some((v) => v > 0));
  const tot = r.monthly.E_total_kWh.map((v) => v / a), top = niceMax(Math.max(...tot, 0.1));
  const y = (v) => (v / top) * (Hh - 24);
  let g = "";
  for (const t of [top / 2, top]) g += `<line x1="${pad}" x2="${W}" y1="${Hh - 14 - y(t)}" y2="${Hh - 14 - y(t)}" stroke="var(--grey-2)"/><text x="${pad - 4}" y="${Hh - 10 - y(t)}" text-anchor="end" class="muted">${fmt(t, t < 10 ? 1 : 0)}</text>`;
  for (let i = 0; i < 12; i++) {
    let base = Hh - 14; const x = pad + i * bw + bw * 0.15, bwi = bw * 0.7;
    for (const [k, label, col] of series) {
      const v = r.monthly[`E_${k}_kWh`][i] / a; const hgt = y(v); base -= hgt;
      g += `<rect x="${x}" y="${base}" width="${bwi}" height="${hgt}" fill="${col}"><title>${MONTHS[i]} ${label} ${fmt(v, 1)} kWh/m²</title></rect>`;
    }
    g += `<text x="${x + bwi / 2}" y="${Hh}" text-anchor="middle">${MONTHS[i]}</text>`;
  }
  g += `<line x1="${pad}" x2="${W}" y1="${Hh - 14}" y2="${Hh - 14}" stroke="#000"/>`;
  const legend = series.map(([, l, c]) => `<span><i style="background:${c}"></i>${l}</span>`).join("");
  return `<svg viewBox="0 -16 ${W} ${Hh + 22}">${g}<text x="0" y="-6" class="muted">kWh/m²</text></svg><div class="legend">${legend}</div>`;
}

function duration(r) {
  const a = r.floor_area_m2, W = 420, Hh = 200, pad = 34;
  const hs = r.duration_kW.heating, cs = r.duration_kW.cooling;
  const top = niceMax(Math.max(...hs.map((p) => p[1]), ...cs.map((p) => p[1]), 0.1) * 1000 / a);
  const x = (h) => pad + (h / 8760) * (W - pad), y = (v) => Hh - 14 - (v * 1000 / a / top) * (Hh - 24);
  const path = (pts) => "M" + pts.map((p) => `${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join("L");
  let g = "";
  for (const t of [top / 2, top]) g += `<line x1="${pad}" x2="${W}" y1="${Hh - 14 - (t / top) * (Hh - 24)}" y2="${Hh - 14 - (t / top) * (Hh - 24)}" stroke="var(--grey-2)"/><text x="${pad - 4}" y="${Hh - 10 - (t / top) * (Hh - 24)}" text-anchor="end" class="muted">${fmt(t)}</text>`;
  for (const hh of [0, 2190, 4380, 6570, 8760]) g += `<text x="${x(hh)}" y="${Hh}" text-anchor="middle" class="muted">${fmt(hh)}</text>`;
  g += `<path d="${path(hs)}" fill="none" stroke="var(--heat)" stroke-width="2"/><path d="${path(cs)}" fill="none" stroke="var(--cool)" stroke-width="2"/>`;
  g += `<line x1="${pad}" x2="${W}" y1="${Hh - 14}" y2="${Hh - 14}" stroke="#000"/>`;
  return `<svg viewBox="0 -16 ${W} ${Hh + 22}">${g}<text x="0" y="-6" class="muted">W/m²</text><text x="${W}" y="-6" text-anchor="end" class="muted">hours of the year, sorted</text></svg>
    <div class="legend"><span><i style="background:var(--heat)"></i>Heating plant</span><span><i style="background:var(--cool)"></i>Cooling plant (sensible + latent)</span></div>`;
}

function balance(r) {
  const b = r.heat_balance_kWh, a = r.floor_area_m2;
  const rows = [["Internal gains", b.gain_internal, 1], ["Solar gains", b.gain_solar, 1], ["Heating", b.Q_H, 1],
    ["Cooling", -b.Q_C, -1], ["Ventilation + infiltration", -b.loss_ventilation, -1], ["Windows", -b.loss_windows, -1],
    ["Opaque elements", -b.loss_opaque, -1]];
  const top = niceMax(Math.max(...rows.map((r) => Math.abs(r[1]) / a)));
  const W = 420, rh = 22, mid = 250, sc = (v) => Math.abs(v / a) / top * (W - mid - 10);
  let g = "";
  rows.forEach(([l, v], i) => {
    const yy = i * rh + 4, wv = sc(v), col = l === "Heating" ? "var(--heat)" : l === "Cooling" ? "var(--cool)" : v >= 0 ? "#000" : "var(--grey-3)";
    g += `<text x="0" y="${yy + 14}">${l}</text>`;
    g += `<rect x="${v >= 0 ? mid : mid - wv}" y="${yy + 3}" width="${wv}" height="${rh - 8}" fill="${col}"/>`;
    g += `<text x="${v >= 0 ? mid + wv + 4 : mid - wv - 4}" y="${yy + 14}" text-anchor="${v >= 0 ? "start" : "end"}" class="muted">${fmt(v / a, 1)}</text>`;
  });
  g += `<line x1="${mid}" x2="${mid}" y1="0" y2="${rows.length * rh + 6}" stroke="#000"/>`;
  return `<svg viewBox="0 0 ${W} ${rows.length * rh + 10}">${g}</svg><p class="small">kWh/m²·year. Gains right, losses left; the remainder is storage in the thermal mass.</p>`;
}

/* ---------------- results ---------------- */
function kpi(name, v, unit, cls = "", d = 0) {
  return `<div class="kpi"><div class="n">${name}</div><div class="v ${cls}">${fmt(v, d)}</div><div class="u">${unit}</div></div>`;
}

function render(r, req) {
  $("empty").classList.add("hidden");
  const k = r.kpi, a = r.floor_area_m2, el = r.electricity_kWh, sz = r.sizing || {};
  const elTotal = Object.values(el).reduce((x, y) => x + y, 0);
  const elRows = END_USES.filter(([key]) => el[key] > 0).map(([key, label, col]) =>
    `<tr><td><i style="display:inline-block;width:9px;height:9px;background:${col};margin-right:6px"></i>${label}</td><td>${fmt(el[key])}</td><td>${fmt(el[key] / a, 1)}</td><td>${fmt(100 * el[key] / elTotal)}%</td></tr>`).join("");
  const fe = Object.entries(r.final_energy_kWh).map(([c, v]) => `<tr><td>${c.replace(/_/g, " ")}</td><td>${fmt(v)}</td><td>${fmt(v / a, 1)}</td></tr>`).join("");
  const eff = (v) => v === null ? "–" : fmt(v, 2);
  const cold = r.design_conditions.heating_99_6_C < -5;
  // plant size: the larger of the sized room capacity and the plant peak (outdoor air, latent, reheat)
  const hp = Math.max(sz.heating_kW || 0, r.plant_load_kW.heating || 0), cp = Math.max(sz.cooling_kW || 0, r.plant_load_kW.cooling || 0);
  $("results").innerHTML = `
    <section class="section"><header><span class="no">06</span><h2>${esc(req.box.name)}</h2>
      <span class="aside">${fmt(a)} m² · ${r.zones.length} zone${r.zones.length > 1 ? "s" : ""} · ${esc(r.systems.heating_system)} · ${esc(r.systems.cooling_system)} · ${r.systems.air_system.replace(/_/g, " ")}</span></header>
      ${cold ? `<div class="warn"><b>Cold climate (heating design ${fmt(r.design_conditions.heating_99_6_C, 1)} °C).</b> FENNEC overstates heating here against EnergyPlus (up to +80 % with outdoor air, more with all-air reheat). Read heating as an upper estimate.</div>` : ""}
      <div class="kpis">
        ${kpi("Heating", k.heating_plant_kWh_m2, `kWh/m²·a delivered · room need ${fmt(k.heating_need_kWh_m2, 1)}`, "heat", 1)}
        ${kpi("Cooling", k.cooling_plant_kWh_m2, `kWh/m²·a delivered · room ${fmt(k.cooling_need_kWh_m2, 1)}, latent ${fmt(k.latent_cooling_kWh_m2, 1)}`, "cool", 1)}
        ${kpi("Electricity", k.electricity_kWh_m2, "kWh/m²·a, all end uses", "", 1)}
        ${kpi("Hot water", k.dhw_kWh_m2, "kWh/m²·a, useful heat", "", 1)}
        ${kpi("Heating plant", hp, `kW · ${fmt(1000 * hp / a)} W/m²`, "heat", 1)}
        ${kpi("Cooling plant", cp, `kW · ${fmt(1000 * cp / a)} W/m²`, "cool", 1)}
        ${kpi("Peak electricity", k.peak_electricity_W_m2, "W/m²", "", 0)}
        ${kpi("Unmet hours", (k.unmet_hours_heating || 0) + (k.unmet_hours_cooling || 0), `occupied h, worst zone · ${k.unmet_hours_heating} heat / ${k.unmet_hours_cooling} cool`)}
      </div>
      <div class="actions" style="margin-top:20px">
        <button class="secondary" id="save">Save as variant</button>
        <button class="secondary" id="dl-csv">Hourly CSV</button>
        <button class="secondary" id="dl-json">FENNEC model (JSON)</button>
      </div>
    </section>
    <div class="two">
      <section class="section chart"><header><span class="no">07</span><h2>Monthly needs</h2><span class="aside">plant, kWh/m²</span></header>${monthlyNeeds(r)}</section>
      <section class="section chart"><header><span class="no">08</span><h2>Electricity</h2><span class="aside">by end use</span></header>${monthlyElectricity(r)}</section>
    </div>
    <div class="two">
      <section class="section chart"><header><span class="no">09</span><h2>Load duration</h2></header>${duration(r)}</section>
      <section class="section chart"><header><span class="no">10</span><h2>Heat balance</h2></header>${balance(r)}</section>
    </div>
    <div class="two">
      <section class="section"><header><span class="no">11</span><h2>System sizes</h2></header>
        <table><thead><tr><th></th><th>Heating</th><th>Cooling</th></tr></thead><tbody>
          <tr><td>Room capacity (sized)</td><td>${fmt(sz.heating_kW, 1)} kW</td><td>${fmt(sz.cooling_kW, 1)} kW</td></tr>
          <tr><td>Plant peak incl. outdoor air, latent <span class="unit">(after unmet hours)</span></td><td>${fmt(r.plant_load_kW.heating, 1)} kW</td><td>${fmt(r.plant_load_kW.cooling, 1)} kW</td></tr>
          <tr><td>Steady design load</td><td>${fmt(sz.heating_design_load_kW, 1)} kW</td><td>–</td></tr>
          <tr><td>Design outdoor temperature</td><td>${fmt(r.design_conditions.heating_99_6_C, 1)} °C</td><td>${fmt(r.design_conditions.cooling_0_4_C, 1)} °C</td></tr>
          <tr><td>Unmet occupied hours</td><td>${fmt(sz.unmet_hours_heating)}</td><td>${fmt(sz.unmet_hours_cooling)}</td></tr>
          <tr><td>Seasonal efficiency (COP / EER)</td><td>${eff(k.seasonal_heating_efficiency)}</td><td>${eff(k.seasonal_cooling_efficiency)}</td></tr>
          <tr><td>Hot-water plant</td><td>${fmt(r.plant_load_kW.dhw, 1)} kW</td><td></td></tr>
        </tbody></table>
        <p class="small">Heating capacity is never below the steady design load (${(sz.heating_limited_by || []).includes("design_load") ? "it sets the size here" : "the unmet-hours search set the size here"}). Overheating: ${fmt(k.overheating_hours_operative)} occupied hours above the cooling setpoint (operative temperature).</p>
      </section>
      <section class="section"><header><span class="no">12</span><h2>Energy</h2><span class="aside">per year</span></header>
        <table><thead><tr><th>Electricity</th><th>kWh</th><th>kWh/m²</th><th>share</th></tr></thead><tbody>${elRows}
          <tr class="total"><td>Total</td><td>${fmt(elTotal)}</td><td>${fmt(elTotal / a, 1)}</td><td>100%</td></tr></tbody></table>
        <table style="margin-top:16px"><thead><tr><th>Final energy by carrier</th><th>kWh</th><th>kWh/m²</th></tr></thead><tbody>${fe}</tbody></table>
      </section>
    </div>
    ${r.zones.length > 1 ? `<section class="section"><header><span class="no">13</span><h2>Zones</h2><span class="aside">each spans all floors; no heat exchange between zones</span></header>
      <table><thead><tr><th>Zone</th><th>Area m²</th><th>Heating kWh/m²</th><th>Cooling kWh/m²</th><th>Heating W/m²</th><th>Cooling W/m²</th><th>Unmet h heat / cool</th><th>Overheating h</th></tr></thead><tbody>
      ${r.zones.map((z) => `<tr><td>${esc(z.name.replace("_", " "))}</td><td>${fmt(z.area_m2)}</td><td class="pos">${fmt(z.heating_kWh_m2, 1)}</td><td class="neg">${fmt(z.cooling_kWh_m2, 1)}</td><td>${fmt(z.heating_W_m2)}</td><td>${fmt(z.cooling_W_m2)}</td><td>${z.unmet_hours_heating} / ${z.unmet_hours_cooling}</td><td>${fmt(z.overheating_hours)}</td></tr>`).join("")}
      </tbody></table><p class="small">Capacities are sized per zone (room side). Delivered heating and cooling include outdoor air and latent loads.</p></section>` : ""}
    <section class="section notes"><header><span class="no">${r.zones.length > 1 ? 14 : 13}</span><h2>Read with care</h2></header>
      <div class="two"><div><div class="label">Limits</div><ul>${r.limits.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
        <div class="label" style="margin-top:12px">Not modelled</div><ul>${r.not_modelled.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>
      <div><div class="label">Box assumptions</div><ul>${r.assumptions.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
        ${r.notes.length ? `<div class="label" style="margin-top:12px">Notes</div><ul>${r.notes.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}</div></div>
      <p class="small">${esc(r.method)} · FENNEC ${esc(r.version)}</p>
    </section>`;
  $("results").classList.remove("hidden");
  $("save").onclick = () => saveVariant(r, req);
  $("dl-csv").onclick = () => download("api/hourly.csv", req, `${req.box.name}_hourly.csv`);
  $("dl-json").onclick = () => download("api/project.json", req, `${req.box.name}.json`);
}

async function download(path, req, filename) {
  try {
    const r = await api(path, req, true);
    const blob = await r.blob(), url = URL.createObjectURL(blob), a = document.createElement("a");
    a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
  } catch (e) { alert(e.message); }
}

/* ---------------- variants ---------------- */
const COMPARE_ROWS = [
    ["Heating delivered", (r) => r.kpi.heating_plant_kWh_m2, "kWh/m²", 1], ["Cooling delivered", (r) => r.kpi.cooling_plant_kWh_m2, "kWh/m²", 1],
    ["  room heating need", (r) => r.kpi.heating_need_kWh_m2, "kWh/m²", 1], ["  room cooling need", (r) => r.kpi.cooling_need_kWh_m2, "kWh/m²", 1],
    ["Latent cooling", (r) => r.kpi.latent_cooling_kWh_m2, "kWh/m²", 1], ["Hot water", (r) => r.kpi.dhw_kWh_m2, "kWh/m²", 1],
    ["Electricity", (r) => r.kpi.electricity_kWh_m2, "kWh/m²", 1],
    ["  heating", (r) => (r.electricity_kWh.heat || 0) / r.floor_area_m2, "kWh/m²", 1],
    ["  cooling", (r) => (r.electricity_kWh.cool || 0) / r.floor_area_m2, "kWh/m²", 1],
    ["  fans", (r) => (r.electricity_kWh.fans || 0) / r.floor_area_m2, "kWh/m²", 1],
    ["Heating plant", (r) => 1000 * Math.max(r.sizing ? r.sizing.heating_kW : 0, r.plant_load_kW.heating) / r.floor_area_m2, "W/m²", 0],
    ["Cooling plant", (r) => 1000 * Math.max(r.sizing ? r.sizing.cooling_kW : 0, r.plant_load_kW.cooling) / r.floor_area_m2, "W/m²", 0],
    ["Peak electricity", (r) => r.kpi.peak_electricity_W_m2, "W/m²", 0],
    ["Overheating hours", (r) => r.kpi.overheating_hours_operative, "h", 0],
    ["Unmet hours, worst zone", (r) => r.kpi.unmet_hours_heating + r.kpi.unmet_hours_cooling, "h", 0],
    ["Floor area", (r) => r.floor_area_m2, "m²", 0],
  ];

function saveVariant(r, req) {
  S.variants.push({ name: req.box.name, r, req: JSON.parse(JSON.stringify(req)) });
  $("nvar").textContent = `(${S.variants.length})`;
  const m = /^(.*?)([A-Z])$/.exec(req.box.name);
  if (m) $("name").value = m[1] + String.fromCharCode(Math.min(90, m[2].charCodeAt(0) + 1));
  renderCompare();
}

function renderCompare() {
  if (!S.variants.length) { $("compare").innerHTML = `<p class="small">Run a case and press <b>Save as variant</b>. Change one input, run again, save again: the table shows what the change does.</p>`; return; }
  const rows = COMPARE_ROWS;
  const base = S.variants[0].r;
  const head = S.variants.map((v, i) => `<th>${esc(v.name)}${i ? "" : " <span class='unit'>base</span>"}<br><button class="secondary" style="padding:2px 8px;font-size:.75rem" data-rm="${i}">remove</button> <button class="secondary" style="padding:2px 8px;font-size:.75rem" data-load="${i}">load</button></th>`).join("");
  const body = rows.map(([label, f, unit, d]) => {
    const b = f(base);
    const cells = S.variants.map((v, i) => {
      const x = f(v.r);
      if (i === 0 || x === null || b === null || b === 0) return `<td>${fmt(x, d)}</td>`;
      const pct = 100 * (x / b - 1);
      return `<td>${fmt(x, d)} <span class="${pct > 0.5 ? "pos" : pct < -0.5 ? "neg" : "small"}" style="font-size:.78rem">${pct > 0 ? "+" : ""}${fmt(pct)}%</span></td>`;
    }).join("");
    return `<tr><td>${label.trim() === label ? label : "<span class='small'>" + label.trim() + "</span>"} <span class="unit">${unit}</span></td>${cells}</tr>`;
  }).join("");
  $("compare").innerHTML = `<div style="overflow-x:auto"><table><thead><tr><th></th>${head}</tr></thead><tbody>${body}</tbody></table></div>
    <p class="small">Inputs that differ from the baseline: ${diffs().map(esc).join("; ") || "none"}.</p>`;
  $("compare").querySelectorAll("[data-rm]").forEach((b) => b.onclick = () => { S.variants.splice(+b.dataset.rm, 1); $("nvar").textContent = S.variants.length ? `(${S.variants.length})` : ""; renderCompare(); });
  $("compare").querySelectorAll("[data-load]").forEach((b) => b.onclick = () => { loadInputs(S.variants[+b.dataset.load].req); show("model"); });
}

function diffs() {
  if (S.variants.length < 2) return [];
  const flat = (o, p = "") => Object.entries(o).flatMap(([k, v]) => v && typeof v === "object" ? flat(v, p + k + ".") : [[p + k, v]]);
  const base = Object.fromEntries(flat({ weather: S.variants[0].req.weather_id, ...S.variants[0].req.box }));
  const out = [];
  S.variants.slice(1).forEach((v) => {
    const d = flat({ weather: v.req.weather_id, ...v.req.box }).filter(([k, x]) => k !== "name" && JSON.stringify(base[k]) !== JSON.stringify(x)).map(([k, x]) => `${k} = ${x}`);
    out.push(`${v.name}: ${d.join(", ") || "same inputs"}`);
  });
  return out;
}

async function loadInputs(req) {
  const b = req.box;
  if (![...$("weather").options].some((o) => o.value === req.weather_id)) {
    if (req.weather_id.startsWith("st:")) await fetchStation(req.weather_id.slice(3), req.weather_id.slice(3));
    else alert("This variant used an uploaded weather file that is not on the server any more: upload it again.");
  }
  if ([...$("weather").options].some((o) => o.value === req.weather_id)) $("weather").value = req.weather_id;
  for (const [k, v] of Object.entries(b)) {
    if (k === "wwr") { for (const f of ["N", "E", "S", "W"]) $(`wwr_${f}`).value = Math.round(v[f] * 100); continue; }
    if (k === "hours") continue;
    const el = $(k); if (!el) continue;
    if (el.type === "checkbox") el.checked = !!v; else el.value = v === null ? "" : (PCT.includes(k) ? Math.round(v * 100) : v);
  }
  $("own_hours").checked = !!b.hours;
  if (b.hours) for (const [k, v] of Object.entries(b.hours)) { const el = $(k); if (el.type === "checkbox") el.checked = v; else el.value = v; }
  $("preset").value = "custom"; toggles(); sketch(); pickWeather();
  for (const [k, v] of Object.entries(b)) if (["latitude", "longitude", "country", "subdivision"].includes(k)) $(k).value = v ?? "";
}

/* ---------------- method page ---------------- */
function method() {
  const o = S.options;
  $("method").innerHTML = `
    <section class="section"><header><span class="no">—</span><h2>Method</h2></header>
    <p>${esc(o.method)}. Each building is one thermal zone: an air node, a surface node and a mass node (ISO 13790 Annex C), solved hour by hour for a year of weather (EPW). Solar on each facade uses the Perez sky model; holidays follow the country (and region) you enter.</p>
    <h3>From needs to plant and electricity</h3>
    <p>The room's heating and cooling need is what the 5R1C model must add or remove to hold the setpoint. The plant adds the outdoor-air treatment (with heat recovery), the latent load (dehumidification to 60 % RH), domestic hot water, and for all-air systems the coil and terminal reheat and the fans. Heat pump and chiller efficiencies follow the hourly temperature lift (a Carnot fraction fixed by one rating point; defaults are the EU Ecolabel minimum values). Capacities are sized as the smallest that keeps occupied unmet hours within 150 h for heating and 150 h for cooling (ASHRAE 90.1's 300 h), and never below the steady design heat loss.</p>
    <h3>Checks</h3>
    <p>Against measurements (LBNL Building 59, hourly HVAC electricity): −7 % bias, CV(RMSE) 44 % with the measured operation described. Against EnergyPlus (DOE medium office, ASHRAE 90.1-2019): humid-climate (Tampa) loads and cooling within a few percent to −16 %; in Denver, cooling −18 % and heating +79 % (with outdoor air) to +148 % (all-air reheat).</p>
    <h3>Limits</h3><ul>${o.limits.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
    <h3>Not modelled</h3><ul>${o.not_modelled.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
    <h3>The box</h3><ul>${o.assumptions.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
    <p class="small">The full input model (any number of zones and surfaces, every parameter) is open in Python: download a run's FENNEC model (JSON) and use <span class="mono">fennec.run(fennec.load("model.json"))</span>.</p>
    </section>`;
}

/* ---------------- wiring ---------------- */
function show(view) {
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${view}`));
  document.querySelectorAll("nav button").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  if (view === "compare") renderCompare();
}

document.querySelectorAll("nav button").forEach((b) => b.onclick = () => show(b.dataset.view));
$("form").addEventListener("submit", run);
$("weather").addEventListener("change", pickWeather);
$("library").addEventListener("change", () => { fillUseTypes(); loadProfile(); });
$("use_type").addEventListener("change", loadProfile);
$("preset").addEventListener("change", () => {
  const p = S.options.envelope_presets[$("preset").value]; if (!p) return;
  $("u_wall").value = p.wall; $("u_roof").value = p.roof; $("u_floor").value = p.floor; $("u_window").value = p.window; $("g_window").value = p.g;
});
["u_wall", "u_roof", "u_floor", "u_window", "g_window"].forEach((id) => $(id).addEventListener("input", () => { $("preset").value = "custom"; }));
["own_hours", "saturday", "air_system"].forEach((id) => $(id).addEventListener("change", toggles));
["length_m", "width_m", "floors", "rotation_deg", "perimeter_depth_m", "wwr_N", "wwr_E", "wwr_S", "wwr_W"].forEach((id) => $(id).addEventListener("input", sketch));
$("zoning").addEventListener("change", () => { toggles(); sketch(); });

/* station search (Climate.OneBuilding) */
let stTimer = null;
function stationList(list, note) {
  const box = $("station-list");
  box.innerHTML = list.length ? list.map((x) => `<button type="button" data-key="${esc(x.key)}">${esc(x.label)}<span>${x.distance_km !== undefined ? fmt(x.distance_km) + " km · " : ""}${esc(x.period)}</span></button>`).join("")
    : `<div class="none">${esc(note || "No station found.")}</div>`;
  box.classList.remove("hidden");
  box.querySelectorAll("button").forEach((b) => b.onclick = () => fetchStation(b.dataset.key, b.textContent));
}
async function searchStations(params) {
  try { const r = await api(`api/stations?${new URLSearchParams(params)}`); stationList(r.stations); }
  catch (e) { stationList([], e.message); }
}
async function fetchStation(key, label) {
  $("station-list").classList.add("hidden");
  $("weather-info").textContent = `Getting ${label} from Climate.OneBuilding…`;
  try {
    const w = await api(`api/stations/${encodeURIComponent(key)}`, {});
    const existing = [...$("weather").options].find((o) => o.value === w.id);
    const opt = existing || addWeather(w); $("weather").value = opt.value;
    if (w.subdivision) $("subdivision").value = w.subdivision;
    pickWeather();
  } catch (e) { $("weather-info").textContent = e.message; }
}
$("station-q").addEventListener("input", () => {
  clearTimeout(stTimer);
  const q = $("station-q").value.trim();
  if (q.length < 2) { $("station-list").classList.add("hidden"); return; }
  stTimer = setTimeout(() => searchStations({ q, limit: 15 }), 200);
});
$("station-q").addEventListener("keydown", (e) => { if (e.key === "Enter") e.preventDefault(); });
$("near").addEventListener("click", () => {
  if ($("latitude").value === "" || $("longitude").value === "") return;
  searchStations({ lat: $("latitude").value, lon: $("longitude").value, limit: 10 });
});

/* variants as a file */
$("vars-save").addEventListener("click", () => {
  if (!S.variants.length) return;
  const data = { fennec_variants: 1, version: S.options.version, saved: new Date().toISOString(), variants: S.variants };
  saveBlob(new Blob([JSON.stringify(data)], { type: "application/json" }), "fennec_variants.json");
});
$("vars-csv").addEventListener("click", () => {
  if (!S.variants.length) return;
  const rows = [["", ...S.variants.map((v) => v.name)], ...COMPARE_ROWS.map(([l, f, u]) => [`${l.trim()} [${u}]`, ...S.variants.map((v) => { const x = f(v.r); return x === null ? "" : x.toFixed(2); })])];
  const csv = rows.map((r) => r.map((c) => /[",\n]/.test(c) ? `"${String(c).replace(/"/g, '""')}"` : c).join(",")).join("\n");
  saveBlob(new Blob([csv], { type: "text/csv" }), "fennec_variants.csv");
});
$("vars-load").addEventListener("change", async () => {
  const f = $("vars-load").files[0]; if (!f) return;
  try {
    const d = JSON.parse(await f.text());
    if (d.fennec_variants !== 1 || !Array.isArray(d.variants) || !d.variants.every((v) => v.name && v.req && v.r && v.r.kpi)) throw new Error("not a FENNEC variants file");
    S.variants = d.variants; $("nvar").textContent = `(${S.variants.length})`; renderCompare();
  } catch (e) { alert(`Could not open the file: ${e.message}`); }
  $("vars-load").value = "";
});
function saveBlob(blob, name) {
  const url = URL.createObjectURL(blob), a = document.createElement("a");
  a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
}
$("upload").addEventListener("change", async () => {
  const f = $("upload").files[0]; if (!f) return;
  const fd = new FormData(); fd.append("file", f);
  $("weather-info").textContent = "Uploading…";
  try {
    const w = await api("api/weather", fd);
    const opt = addWeather(w); $("weather").value = opt.value; pickWeather();
  } catch (e) { $("weather-info").textContent = e.message; }
  $("upload").value = "";
});

init().catch((e) => { $("empty").textContent = `Could not load the app: ${e.message}`; });
