/* SM01_Geographic Interactive World Map & Corporate Hierarchy Workbench */

const state = {
  data: { version: "1.0.0", updated_at: "", countries: [] },
  wbSummary: {},              // 217 countries from World Bank
  wbByName: {},
  selectedCountryIso: null,   // null = Overview mode (shows only major relation arcs)
  selectedCompanyId: null,
  ephemeralCountry: null,     // Dynamic profile for any non-stored world country
  selectedTradeFilter: null,  // { kind, label }
  metric: "gdp",
  showArcs: true,
  search: "",
  worldTopo: null,
  worldFeatures: [],
  zoomBehavior: null,
  svg: null,
  mapGroup: null,
  projection: null,
};

const ISO_NUMERIC_TO_A2 = {
  "410": "KR", "840": "US", "156": "CN", "392": "JP", "158": "TW",
  "276": "DE", "528": "NL", "826": "GB", "250": "FR", "356": "IN",
  "682": "SA", "756": "CH", "124": "CA", "484": "MX", "036": "AU",
  "076": "BR", "643": "RU", "380": "IT", "724": "ES", "702": "SG",
};

const FALLBACK_THUMB =
  "data:image/svg+xml;utf8," +
  encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="76" height="54" viewBox="0 0 76 54">
      <rect width="76" height="54" fill="#172133"/>
      <text x="38" y="31" text-anchor="middle" fill="#38bdf8" font-family="sans-serif" font-size="11" font-weight="bold">NEWS</text>
    </svg>`
  );

const WB_NAME_ALIASES = {
  "united states of america": "US", "vietnam": "VN", "russia": "RU", "south korea": "KR",
  "north korea": "KP", "iran": "IR", "egypt": "EG", "turkey": "TR", "türkiye": "TR",
  "venezuela": "VE", "syria": "SY", "laos": "LA", "brunei": "BN", "ivory coast": "CI",
  "dem. rep. congo": "CD", "congo": "CG", "tanzania": "TZ", "bolivia": "BO",
  "czechia": "CZ", "czech republic": "CZ", "slovakia": "SK", "taiwan": "TW",
  "united kingdom": "GB", "netherlands": "NL", "switzerland": "CH",
};

function findWbForFeature(d) {
  const a2 = ISO_NUMERIC_TO_A2[String(d.id).padStart(3, "0")];
  if (a2 && state.wbSummary[a2]) return state.wbSummary[a2];
  const low = (d.properties?.name || "").trim().toLowerCase();
  if (WB_NAME_ALIASES[low] && state.wbSummary[WB_NAME_ALIASES[low]]) {
    return state.wbSummary[WB_NAME_ALIASES[low]];
  }
  if (state.wbByName[low]) return state.wbByName[low];
  for (const [k, v] of Object.entries(state.wbByName)) {
    if (low && (k.includes(low) || low.includes(k))) return v;
  }
  return null;
}

// ---------- Data Sync ----------
async function loadData() {
  const [dataRes, wbRes] = await Promise.all([fetch("/api/data"), fetch("/api/world-summary")]);
  state.data = await dataRes.json();
  state.wbSummary = await wbRes.json();
  state.wbByName = {};
  for (const v of Object.values(state.wbSummary)) {
    state.wbByName[v.name_en.toLowerCase()] = v;
  }
}

async function saveData() {
  const statusEl = document.getElementById("save-status");
  statusEl.textContent = "저장 중...";
  statusEl.classList.add("saving");
  try {
    const res = await fetch("/api/data", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(state.data),
    });
    const out = await res.json();
    if (!res.ok) throw new Error(out.error || "Save failed");
    state.data.updated_at = out.updated_at;
    statusEl.textContent = "동기화됨";
  } catch (err) {
    statusEl.textContent = "저장 오류";
    alert("데이터 저장 실패: " + err.message);
  } finally {
    statusEl.classList.remove("saving");
  }
}

function getCountry(iso) {
  if (!iso) return null;
  const up = iso.toUpperCase();
  const found = state.data.countries.find((c) => c.iso_a2.toUpperCase() === up);
  if (found) return found;
  if (state.ephemeralCountry && state.ephemeralCountry.iso_a2.toUpperCase() === up) {
    return state.ephemeralCountry;
  }
  if (state.wbSummary[up]) {
    return state.wbSummary[up];
  }
  return null;
}

window.selectAnyCountryByIso = function (iso) {
  const up = (iso || "").toUpperCase();
  if (!up) return;
  if (state.data.countries.some((c) => c.iso_a2.toUpperCase() === up)) {
    selectCountry(up);
    return;
  }
  const wb = state.wbSummary[up];
  if (wb) {
    selectWorldFeatureCountry(wb.name_en, "", wb.coordinates[0], wb.coordinates[1], wb.iso_a2);
  }
};

function getCompany(companyId) {
  for (const country of state.data.countries) {
    const found = (country.companies || []).find((co) => co.id === companyId);
    if (found) return { country, company: found };
  }
  if (state.ephemeralCountry) {
    const found = (state.ephemeralCountry.companies || []).find((co) => co.id === companyId);
    if (found) return { country: state.ephemeralCountry, company: found };
  }
  return null;
}

// ---------- Metric Helpers ----------
function getMetricValue(country) {
  switch (state.metric) {
    case "gdp": return country.economy?.gdp_usd_trillion || 0;
    case "tech": return country.science_tech?.tech_level_score || 0;
    case "stability": return country.politics?.political_stability_score || 0;
    case "companies": return (country.companies || []).length;
    default: return 0;
  }
}

function getMetricColor(val) {
  const domains = { gdp: [0.5, 30], tech: [60, 100], stability: [60, 95], companies: [1, 10] };
  const [min, max] = domains[state.metric] || [0, 100];
  const t = Math.max(0, Math.min(1, (val - min) / (max - min)));
  return d3.interpolateYlGnBu(0.25 + t * 0.72);
}

// ---------- Map Rendering ----------
async function initMap() {
  const container = document.getElementById("map-container");
  const width = container.clientWidth || 900;
  const height = container.clientHeight || 600;

  const svg = d3.select("#world-svg").attr("viewBox", `0 0 ${width} ${height}`);
  state.svg = svg;
  state.mapGroup = svg.append("g").attr("class", "map-layer");

  state.projection = d3.geoNaturalEarth1()
    .scale(width / 5.4)
    .translate([width / 2, height / 2 + 15]);

  state.zoomBehavior = d3.zoom()
    .scaleExtent([1, 8])
    .on("zoom", (event) => state.mapGroup.attr("transform", event.transform));
  svg.call(state.zoomBehavior);

  try {
    const topo = await d3.json("https://cdn.jsdelivr.net/npm/world-atlas@2/countries-110m.json");
    state.worldTopo = topo;
    state.worldFeatures = topojson.feature(topo, topo.objects.countries).features;
    state.worldNeighbors = topojson.neighbors(topo.objects.countries.geometries);
  } catch (e) {
    console.warn("World Atlas TopoJSON load failed, using coordinate grid fallback.", e);
  }

  renderMap();
}

function getTopoNeighborsForIso(isoA2, topoId) {
  if (!state.worldFeatures.length || !state.worldNeighbors) return [];
  const idx = state.worldFeatures.findIndex((f) => {
    if (topoId && String(f.id) === String(topoId)) return true;
    const wb = findWbForFeature(f);
    return wb && wb.iso_a2 === isoA2;
  });
  if (idx < 0) return [];
  const neighborIndices = state.worldNeighbors[idx] || [];
  const results = [];
  for (const nIdx of neighborIndices) {
    const nf = state.worldFeatures[nIdx];
    const wb = nf ? findWbForFeature(nf) : null;
    if (wb && wb.iso_a2 && wb.iso_a2 !== isoA2) {
      results.push(wb);
    }
  }
  return results;
}

function computeVisibleArcs() {
  const arcPairs = [];
  const seen = new Set();
  const isOverview = !state.selectedCountryIso && !state.selectedCompanyId;

  const addArc = (src, tgt, type, summary) => {
    if (!src?.coordinates || !tgt?.coordinates) return;
    if (!src.coordinates[0] && !src.coordinates[1]) return;
    if (!tgt.coordinates[0] && !tgt.coordinates[1]) return;
    const key = [src.iso_a2, tgt.iso_a2, type === "competitor" ? "comp" : "geo"].sort().join("-");
    if (seen.has(key)) return;
    seen.add(key);
    arcPairs.push({ source: src, target: tgt, type, summary });
  };

  // 1. Stored countries' geopolitical arcs
  for (const c of state.data.countries) {
    for (const rel of c.geopolitics?.relations || []) {
      const target = getCountry(rel.target_iso);
      if (!target) continue;
      if (isOverview) {
        if (!rel.major) continue;
      } else if (state.selectedCountryIso) {
        if (c.iso_a2 !== state.selectedCountryIso && target.iso_a2 !== state.selectedCountryIso) continue;
      }
      addArc(c, target, rel.type, rel.summary);
    }
  }

  // 2. Ephemeral (any of 217 world countries) geopolitical arcs + border neighbors
  if (state.selectedCountryIso && state.ephemeralCountry && state.ephemeralCountry.iso_a2 === state.selectedCountryIso) {
    const ec = state.ephemeralCountry;
    for (const rel of ec.geopolitics?.relations || []) {
      const target = getCountry(rel.target_iso);
      if (target) addArc(ec, target, rel.type, rel.summary);
    }
  }

  // 3. Selected country's TopoJSON border neighbors (when focused on any country)
  if (state.selectedCountryIso && !state.selectedCompanyId) {
    const sel = getCountry(state.selectedCountryIso);
    if (sel) {
      const neighbors = getTopoNeighborsForIso(sel.iso_a2, sel._topoId);
      for (const nb of neighbors) {
        addArc(sel, nb, "partner", "국경 인접국");
      }
    }
  }

  // 4. If a company is selected, add cross-border competitor arcs
  if (state.selectedCompanyId) {
    const res = getCompany(state.selectedCompanyId);
    if (res) {
      const srcCountry = res.country;
      for (const comp of res.company.competitors || []) {
        const target = getCountry(comp.country_iso);
        if (!target || target.iso_a2 === srcCountry.iso_a2) continue;
        addArc(srcCountry, target, "competitor", comp.name);
      }
    }
  }

  return arcPairs;
}

function renderMap() {
  if (!state.mapGroup || !state.projection) return;
  const g = state.mapGroup;
  g.selectAll("*").remove();

  const path = d3.geoPath().projection(state.projection);
  const tooltip = document.getElementById("map-tooltip");

  // Ocean background click -> Reset to Overview (major arcs only)
  g.append("rect")
    .attr("width", 4000)
    .attr("height", 2500)
    .attr("x", -1500)
    .attr("y", -800)
    .attr("fill", "transparent")
    .on("click", () => resetToOverview());

  // Graticule
  g.append("path")
    .datum(d3.geoGraticule10())
    .attr("d", path)
    .attr("fill", "none")
    .attr("stroke", "rgba(56, 189, 248, 0.08)")
    .attr("stroke-width", 0.5);

  // All World Countries Polygons (every country interactive!)
  if (state.worldFeatures.length) {
    g.selectAll("path.country-land")
      .data(state.worldFeatures)
      .enter()
      .append("path")
      .attr("class", (d) => {
        const a2 = ISO_NUMERIC_TO_A2[String(d.id).padStart(3, "0")];
        const tracked = a2 && state.data.countries.some((c) => c.iso_a2 === a2);
        const isSelected =
          (a2 && a2 === state.selectedCountryIso) ||
          (state.ephemeralCountry && state.ephemeralCountry._topoId === String(d.id));
        return `country-land ${tracked ? "tracked" : ""} ${isSelected ? "selected" : ""}`;
      })
      .attr("d", path)
      .style("fill", (d) => {
        const a2 = ISO_NUMERIC_TO_A2[String(d.id).padStart(3, "0")];
        const c = a2 ? state.data.countries.find((x) => x.iso_a2 === a2) : null;
        if (c) return getMetricColor(getMetricValue(c));
        const wb = findWbForFeature(d);
        if (!wb) return "#172133";
        const val =
          state.metric === "gdp" ? wb.gdp_usd_trillion :
          state.metric === "tech" ? wb.tech_level_score :
          state.metric === "stability" ? wb.political_stability_score : 0;
        return state.metric === "companies" ? "#1b2840" : getMetricColor(val);
      })
      .on("mouseenter", (event, d) => {
        const a2 = ISO_NUMERIC_TO_A2[String(d.id).padStart(3, "0")];
        const c = a2 ? state.data.countries.find((x) => x.iso_a2 === a2) : null;
        if (c) {
          tooltip.innerHTML = `
            <strong>${c.name_ko} (${c.iso_a2})</strong><br/>
            GDP: $${c.economy.gdp_usd_trillion}T · 기술: ${c.science_tech.tech_level_score}/100<br/>
            정치안정성: ${c.politics.political_stability_score}/100 · 기업: ${(c.companies || []).length}개
          `;
        } else {
          const wb = findWbForFeature(d);
          if (wb) {
            tooltip.innerHTML = `
              <strong>${wb.name_ko} (${wb.iso_a2})</strong><br/>
              GDP: $${wb.gdp_usd_trillion}T · 인구: ${wb.population_million}M명<br/>
              기술: ${wb.tech_level_score}/100 · 클릭하여 상세/뉴스 조회
            `;
          } else {
            const name = d.properties?.name || `Country #${d.id}`;
            tooltip.innerHTML = `<strong>${name}</strong><br/><span style="color:#93a4bf">클릭하여 국가 정보·뉴스 조회</span>`;
          }
        }
        tooltip.classList.remove("hidden");
        tooltip.style.left = `${event.offsetX + 14}px`;
        tooltip.style.top = `${event.offsetY + 14}px`;
      })
      .on("mousemove", (event) => {
        tooltip.style.left = `${event.offsetX + 14}px`;
        tooltip.style.top = `${event.offsetY + 14}px`;
      })
      .on("mouseleave", () => tooltip.classList.add("hidden"))
      .on("click", (_, d) => {
        const a2 = ISO_NUMERIC_TO_A2[String(d.id).padStart(3, "0")];
        if (a2 && state.data.countries.some((c) => c.iso_a2 === a2)) {
          selectCountry(a2);
        } else {
          const wb = findWbForFeature(d);
          const centroid = d3.geoCentroid(d);
          selectWorldFeatureCountry(
            d.properties?.name || wb?.name_en || "",
            String(d.id),
            centroid[1],
            centroid[0],
            wb?.iso_a2 || ""
          );
        }
      });
  }

  // Relation Arcs (Filtered: Overview = major only; Selected = country/company arcs)
  if (state.showArcs) {
    const arcPairs = computeVisibleArcs();
    g.selectAll("path.relation-arc")
      .data(arcPairs)
      .enter()
      .append("path")
      .attr("class", (d) => `relation-arc ${d.type}`)
      .attr("d", (d) => {
        const p1 = state.projection([d.source.coordinates[1], d.source.coordinates[0]]);
        const p2 = state.projection([d.target.coordinates[1], d.target.coordinates[0]]);
        if (!p1 || !p2) return "";
        const dx = p2[0] - p1[0];
        const dy = p2[1] - p1[1];
        const dr = Math.sqrt(dx * dx + dy * dy) * 1.25;
        return `M${p1[0]},${p1[1]}A${dr},${dr} 0 0,1 ${p2[0]},${p2[1]}`;
      });
  }

  // Country Markers (Stored countries + active ephemeral country)
  const markerCountries = [...state.data.countries];
  if (state.ephemeralCountry && state.selectedCountryIso === state.ephemeralCountry.iso_a2) {
    markerCountries.push(state.ephemeralCountry);
  }

  const markers = g.selectAll("g.country-marker")
    .data(markerCountries)
    .enter()
    .append("g")
    .attr("class", "country-marker")
    .attr("transform", (d) => {
      const pt = state.projection([d.coordinates[1], d.coordinates[0]]);
      return pt ? `translate(${pt[0]}, ${pt[1]})` : "translate(-999,-999)";
    })
    .on("click", (_, d) => selectCountry(d.iso_a2))
    .on("mouseenter", (event, d) => {
      tooltip.innerHTML = `
        <strong>${d.name_ko} (${d.iso_a2})</strong><br/>
        GDP: $${d.economy.gdp_usd_trillion}T · 기술: ${d.science_tech.tech_level_score}/100<br/>
        정치안정성: ${d.politics.political_stability_score}/100 · 기업: ${(d.companies || []).length}개
      `;
      tooltip.classList.remove("hidden");
      tooltip.style.left = `${event.offsetX + 14}px`;
      tooltip.style.top = `${event.offsetY + 14}px`;
    })
    .on("mousemove", (event) => {
      tooltip.style.left = `${event.offsetX + 14}px`;
      tooltip.style.top = `${event.offsetY + 14}px`;
    })
    .on("mouseleave", () => tooltip.classList.add("hidden"));

  markers.append("circle")
    .attr("r", (d) => {
      const base = d.iso_a2 === state.selectedCountryIso ? 9 : 6;
      return base + Math.min(5, (d.companies || []).length * 0.5);
    })
    .attr("fill", (d) =>
      d.iso_a2 === state.selectedCountryIso ? "#f59e0b" : getMetricColor(getMetricValue(d))
    );

  markers.append("text")
    .attr("y", -11)
    .attr("text-anchor", "middle")
    .text((d) => d.name_ko);

  renderLegend();
}

function renderLegend() {
  const legend = document.getElementById("map-legend");
  const isOverview = !state.selectedCountryIso && !state.selectedCompanyId;
  const modeBadge = isOverview
    ? `<span style="color:#38bdf8">전체 보기 (핵심 관계선만 표시)</span>`
    : `<span style="color:#f59e0b">포커스 모드</span> <button class="btn btn-ghost btn-sm" style="padding:1px 6px" onclick="resetToOverview()">전체 보기</button>`;

  legend.innerHTML = `
    ${modeBadge}
    <span class="legend-item"><span class="legend-line" style="background:#22c55e"></span>동맹</span>
    <span class="legend-item"><span class="legend-line" style="background:#38bdf8"></span>파트너</span>
    <span class="legend-item"><span class="legend-line" style="background:#ef4444"></span>경쟁</span>
    <span class="legend-item"><span class="legend-line" style="background:#f59e0b"></span>긴장</span>
    <span class="legend-item"><span class="legend-line" style="background:#ec4899"></span>기업경쟁</span>
  `;
}

// ---------- Left Hierarchy Tree ----------
function renderHierarchyTree() {
  const treeEl = document.getElementById("hierarchy-tree");
  const pillsEl = document.getElementById("summary-pills");
  const q = state.search.trim().toLowerCase();

  const totalCountries = state.data.countries.length;
  const totalCompanies = state.data.countries.reduce((acc, c) => acc + (c.companies || []).length, 0);
  pillsEl.innerHTML = `
    <span class="pill">주요국 ${totalCountries}개 (지도 전체 작동)</span>
    <span class="pill">주요기업 ${totalCompanies}개</span>
  `;

  let html = state.data.countries
    .map((country) => {
      const companies = country.companies || [];
      const countryMatch =
        !q ||
        country.name_ko.toLowerCase().includes(q) ||
        country.name_en.toLowerCase().includes(q) ||
        country.iso_a2.toLowerCase().includes(q) ||
        (country.industry_trade?.major_industries || []).some((i) => i.toLowerCase().includes(q));

      const matchedCompanies = companies.filter(
        (co) =>
          !q ||
          co.name_ko.toLowerCase().includes(q) ||
          co.name_en.toLowerCase().includes(q) ||
          co.ticker.toLowerCase().includes(q) ||
          co.sector.toLowerCase().includes(q) ||
          (co.products || []).some((p) => p.toLowerCase().includes(q))
      );

      if (!countryMatch && matchedCompanies.length === 0) return "";
      const listToShow = countryMatch && !q ? companies : matchedCompanies.length ? matchedCompanies : companies;
      const isCountryActive = state.selectedCountryIso === country.iso_a2 && !state.selectedCompanyId;

      return `
        <div class="tree-country">
          <div class="tree-country-header ${isCountryActive ? "active" : ""}" onclick="selectCountry('${country.iso_a2}')">
            <div class="tree-country-title">
              <span class="iso-tag">${country.iso_a2}</span>
              <span>${country.name_ko}</span>
            </div>
            <span class="ticker-mini">${companies.length}개</span>
          </div>
          <div class="tree-company-list">
            ${listToShow
              .map(
                (co) => `
              <div class="tree-company-item ${state.selectedCompanyId === co.id ? "active" : ""}"
                   onclick="selectCompany('${co.id}')">
                <span>${co.name_ko}</span>
                <span class="ticker-mini">${co.ticker}</span>
              </div>
            `
              )
              .join("")}
          </div>
        </div>
      `;
    })
    .join("");

  // Also search all 217 World Bank countries in Korean & English
  if (q && Object.keys(state.wbSummary).length) {
    const storedIso = new Set(state.data.countries.map((c) => c.iso_a2));
    const worldMatches = Object.values(state.wbSummary)
      .filter((wb) => {
        if (storedIso.has(wb.iso_a2)) return false;
        return (
          wb.name_ko.toLowerCase().includes(q) ||
          wb.name_en.toLowerCase().includes(q) ||
          wb.iso_a2.toLowerCase() === q
        );
      })
      .slice(0, 10);

    if (worldMatches.length) {
      html += `<div style="padding:8px 4px 4px;font-size:11px;color:var(--accent)">전 세계 국가 검색 (World Bank ${Object.keys(state.wbSummary).length}개국)</div>`;
      html += worldMatches
        .map((wb) => {
          const safeName = wb.name_en.replace(/'/g, "\\'");
          return `
            <div class="tree-country" style="cursor:pointer" onclick="selectWorldFeatureCountry('${safeName}', '', ${wb.coordinates[0]}, ${wb.coordinates[1]}, '${wb.iso_a2}')">
              <div class="tree-country-header">
                <div class="tree-country-title">
                  <span class="iso-tag">${wb.iso_a2}</span>
                  <span>${wb.name_ko}</span>
                </div>
                <span class="ticker-mini">$${wb.gdp_usd_trillion}T</span>
              </div>
            </div>
          `;
        })
        .join("");
    }
  }

  treeEl.innerHTML = html || `<div style="padding:16px;color:var(--text-muted)">검색 결과가 없습니다.</div>`;
}

// ---------- Selection & Inspector ----------
window.resetToOverview = function () {
  state.selectedCountryIso = null;
  state.selectedCompanyId = null;
  state.ephemeralCountry = null;
  state.selectedTradeFilter = null;
  renderHierarchyTree();
  renderMap();
  document.getElementById("inspector").innerHTML = `
    <div class="inspector-empty">
      <h3>전체 세계지도 보기 (핵심 관계선 모드)</h3>
      <p>평소에는 핵심 글로벌 전략 관계선만 표시됩니다.<br/>지도 위 <strong>모든 국가</strong>나 좌측 트리의 <strong>기업</strong>을 선택하면 상세 정보, 전체 관계선, 담당 기업, 최근 주요 뉴스를 확인할 수 있습니다.</p>
    </div>
  `;
};

window.selectWorldFeatureCountry = async function (name, topoId, lat, lng, isoA2 = "") {
  const inspector = document.getElementById("inspector");
  inspector.innerHTML = `<div class="inspector-empty"><h3>${name}</h3><p>전 세계 국가 데이터를 불러오는 중...</p></div>`;
  try {
    const res = await fetch(
      `/api/country-lookup?name=${encodeURIComponent(name)}&iso=${encodeURIComponent(topoId)}&iso_a2=${encodeURIComponent(isoA2)}&lat=${lat}&lng=${lng}`
    );
    const profile = await res.json();
    profile._topoId = topoId;
    const topoNeighbors = getTopoNeighborsForIso(profile.iso_a2, topoId);
    if (topoNeighbors.length) {
      profile.geopolitics.neighbors = topoNeighbors.map((n) => n.iso_a2);
    }
    const existing = state.data.countries.find((c) => c.iso_a2 === profile.iso_a2);
    if (existing) {
      selectCountry(existing.iso_a2);
      return;
    }
    state.ephemeralCountry = profile;
    state.selectedCountryIso = profile.iso_a2;
    state.selectedCompanyId = null;
    state.selectedTradeFilter = null;
    renderHierarchyTree();
    renderMap();
    renderCountryInspector(profile.iso_a2);
  } catch (err) {
    inspector.innerHTML = `<div class="inspector-empty"><h3>조회 실패</h3><p>${err.message}</p></div>`;
  }
};

window.saveEphemeralCountry = async function () {
  if (!state.ephemeralCountry) return;
  const copy = { ...state.ephemeralCountry };
  delete copy._ephemeral;
  delete copy._topoId;
  state.data.countries.push(copy);
  state.ephemeralCountry = null;
  await saveData();
  selectCountry(copy.iso_a2);
};

window.selectCountry = function (iso) {
  state.selectedCountryIso = iso;
  state.selectedCompanyId = null;
  state.selectedTradeFilter = null;
  renderHierarchyTree();
  renderMap();
  renderCountryInspector(iso);
};

window.selectCompany = function (companyId) {
  const res = getCompany(companyId);
  if (!res) return;
  state.selectedCountryIso = res.country.iso_a2;
  state.selectedCompanyId = companyId;
  state.selectedTradeFilter = null;
  renderHierarchyTree();
  renderMap();
  renderCompanyInspector(res.country, res.company);
};

// ---------- Trade Tag -> Responsible Companies ----------
function findCompaniesForTradeTag(country, tag) {
  const norm = tag.toLowerCase();
  const tokens = norm.split(/[·/,()\s]+/).filter((t) => t.length >= 2);

  const scoreCompany = (co) => {
    const haystack = [
      ...(co.trade_tags || []),
      co.sector || "",
      co.sub_industry || "",
      ...(co.products || []),
      ...(co.services || []),
      ...(co.analysis_knowhow?.value_chain?.key_suppliers || []),
    ]
      .join(" ")
      .toLowerCase();

    if ((co.trade_tags || []).some((t) => t.toLowerCase() === norm)) return 10;
    let score = 0;
    for (const tk of tokens) {
      if (haystack.includes(tk)) score += 2;
    }
    return score;
  };

  const domestic = (country.companies || [])
    .map((co) => ({ co, country, score: scoreCompany(co), isDomestic: true }))
    .filter((x) => x.score > 0)
    .sort((a, b) => b.score - a.score);

  if (domestic.length) return domestic;

  // Fallback: always return this country's major companies if any exist
  if ((country.companies || []).length > 0) {
    return country.companies.map((co) => ({ co, country, score: 1, isDomestic: true }));
  }

  const globalMatches = [];
  for (const c of state.data.countries) {
    for (const co of c.companies || []) {
      const s = scoreCompany(co);
      if (s > 0) globalMatches.push({ co, country: c, score: s, isDomestic: false });
    }
  }
  globalMatches.sort((a, b) => b.score - a.score);
  return globalMatches.slice(0, 5);
}

window.selectTradeTag = function (iso, kind, label) {
  if (state.selectedTradeFilter && state.selectedTradeFilter.label === label && state.selectedTradeFilter.kind === kind) {
    state.selectedTradeFilter = null;
  } else {
    state.selectedTradeFilter = { kind, label };
  }
  renderCountryInspector(iso, { skipNews: true });
};

// ---------- News Loader (Thumbnails + Headlines) ----------
async function loadNewsInto(containerId, query, mode = "country", iso = "") {
  const box = document.getElementById(containerId);
  if (!box) return;
  box.innerHTML = `<p style="color:var(--text-muted);font-size:11px">최근 주요 뉴스 검색 및 한국어 번역 중...</p>`;
  try {
    const res = await fetch(
      `/api/news?q=${encodeURIComponent(query)}&mode=${encodeURIComponent(mode)}&iso=${encodeURIComponent(iso)}&limit=4`
    );
    const payload = await res.json();
    const items = payload.items || [];
    if (!items.length) {
      box.innerHTML = `<p style="color:var(--text-muted);font-size:11px">조건에 맞는 최근 뉴스가 없습니다.</p>`;
      return;
    }
    box.innerHTML = `<div class="news-list">${items
      .map(
        (it) => `
      <a class="news-item" href="${it.link}" target="_blank" rel="noopener noreferrer" title="${(it.original_title || it.title).replace(/"/g, "&quot;")}">
        <img class="news-thumb" src="${it.thumbnail || FALLBACK_THUMB}" alt="news"
             onerror="this.onerror=null;this.src='${FALLBACK_THUMB}';" />
        <div class="news-meta">
          <div class="news-headline">${it.title}</div>
          <div class="news-source">${it.source || "Major Press"} · ${it.pubDate ? it.pubDate.slice(0, 16) : ""}</div>
        </div>
      </a>
    `
      )
      .join("")}</div>`;
  } catch (err) {
    box.innerHTML = `<p style="color:var(--text-muted);font-size:11px">뉴스를 불러오지 못했습니다.</p>`;
  }
}

function renderCountryInspector(iso, opts = {}) {
  const c = getCountry(iso);
  if (!c) return;
  const el = document.getElementById("inspector");
  const prevNewsHtml = opts.skipNews ? document.getElementById("news-box")?.innerHTML : null;

  const relTags = (c.geopolitics?.relations || [])
    .map((r) => {
      const targetExists = !!getCountry(r.target_iso);
      const cls = `tag ${r.type} ${targetExists ? "clickable" : ""}`;
      const onclick = targetExists ? `onclick="selectAnyCountryByIso('${r.target_iso}')"` : "";
      return `<span class="${cls}" ${onclick} title="${r.summary}">${r.target_iso} (${r.type})</span>`;
    })
    .join("");

  const renderTradeTags = (items, kind, extraClass = "") =>
    (items || [])
      .map((x) => {
        const active =
          state.selectedTradeFilter &&
          state.selectedTradeFilter.kind === kind &&
          state.selectedTradeFilter.label === x;
        const safe = x.replace(/'/g, "\\'");
        return `<span class="tag ${extraClass} clickable ${active ? "selected-trade" : ""}"
          onclick="selectTradeTag('${c.iso_a2}', '${kind}', '${safe}')">${x}</span>`;
      })
      .join("");

  let tradeDrilldownHtml = "";
  if (state.selectedTradeFilter) {
    const matches = findCompaniesForTradeTag(c, state.selectedTradeFilter.label);
    tradeDrilldownHtml = `
      <div class="trade-drilldown">
        <div class="trade-drilldown-header">
          <span>'${state.selectedTradeFilter.label}' 담당 주요기업 (${matches.length}개)</span>
          <button class="btn btn-ghost btn-sm" style="padding:1px 6px" onclick="selectTradeTag('${c.iso_a2}', '${state.selectedTradeFilter.kind}', '${state.selectedTradeFilter.label.replace(/'/g, "\\'")}')">닫기</button>
        </div>
        ${
          matches.length
            ? matches
                .map(
                  ({ co, country, isDomestic }) => `
            <div class="company-mini-card" onclick="selectCompany('${co.id}')">
              <div>
                <strong>${co.name_ko}</strong> <span class="ticker-mini">${co.ticker}</span>
                <div class="kv-label">${isDomestic ? "자국 기업" : `글로벌 밸류체인 (${country.name_ko})`} · ${co.sector_rank_global || co.sector}</div>
              </div>
              <span class="moat-badge moat-${co.analysis_knowhow?.moat?.rating || "Narrow"}">${co.analysis_knowhow?.moat?.rating || "N/A"}</span>
            </div>
          `
                )
                .join("")
            : `<p style="color:var(--text-muted);font-size:11px">연결된 주요기업이 없습니다. '+ 기업' 버튼으로 추가할 수 있습니다.</p>`
        }
      </div>
    `;
  }

  const companyCards = (c.companies || [])
    .map(
      (co) => `
      <div class="company-mini-card" onclick="selectCompany('${co.id}')">
        <div>
          <strong>${co.name_ko}</strong> <span class="ticker-mini">${co.ticker}</span>
          <div class="kv-label">${co.sector} · ${co.sector_rank_global || ""}</div>
        </div>
        <span class="moat-badge moat-${co.analysis_knowhow?.moat?.rating || "Narrow"}">
          ${co.analysis_knowhow?.moat?.rating || "N/A"}
        </span>
      </div>
    `
    )
    .join("");

  const saveEphemeralBtn = c._ephemeral
    ? `<button class="btn btn-primary btn-sm" onclick="saveEphemeralCountry()">이 국가 저장</button>`
    : `<button class="btn btn-secondary btn-sm" onclick="openCountryModal('${c.iso_a2}')">편집</button>
       <button class="btn btn-primary btn-sm" onclick="openCompanyModal('${c.iso_a2}', null)">+ 기업</button>`;

  el.innerHTML = `
    <div class="inspector-header">
      <div>
        <div class="inspector-title">${c.name_ko} (${c.name_en})</div>
        <div class="inspector-sub">${c.iso_a2} · ${c.region} · ${c.economy.economic_tier || ""}</div>
      </div>
      <div class="inspector-actions">${saveEphemeralBtn}</div>
    </div>

    <div class="section-card">
      <h3>최근 주요 사회·정책 뉴스 (대표언론 · 한국어 번역)</h3>
      <div id="news-box">${prevNewsHtml || ""}</div>
    </div>

    <div class="section-card">
      <h3>거시 · 경제 · 과학기술 · 인구</h3>
      <div class="kv-grid">
        <div class="kv-item"><div class="kv-label">경제규모 (GDP)</div><div class="kv-value">$${c.economy.gdp_usd_trillion}T (${c.economy.gdp_growth_pct}% 성장)</div></div>
        <div class="kv-item"><div class="kv-label">1인당 GDP / 지수</div><div class="kv-value">$${Number(c.economy.gdp_per_capita_usd).toLocaleString()} · ${c.economy.market_index}</div></div>
        <div class="kv-item"><div class="kv-label">과학기술 수준</div><div class="kv-value">${c.science_tech.tech_level_score}/100 (R&D ${c.science_tech.rd_pct_of_gdp}%)</div></div>
        <div class="kv-item"><div class="kv-label">인구 / 중위연령</div><div class="kv-value">${c.demographics.population_million}M명 · ${c.demographics.median_age}세</div></div>
      </div>
      <div class="tag-list">${(c.science_tech.key_tech_domains || []).map((t) => `<span class="tag">${t}</span>`).join("")}</div>
      <p style="margin-top:8px;color:var(--text-muted);line-height:1.45">${c.science_tech.innovation_summary || ""}</p>
    </div>

    <div class="section-card">
      <h3>정치 안정성 · 지도자 성향 · 지정학</h3>
      <div class="kv-grid">
        <div class="kv-item"><div class="kv-label">정치 안정성 점수</div><div class="kv-value">${c.politics.political_stability_score} / 100</div></div>
        <div class="kv-item"><div class="kv-label">지도체제</div><div class="kv-value">${c.politics.leader_name}</div></div>
        <div class="kv-item" style="grid-column:1/-1"><div class="kv-label">지도자 성향</div><div class="kv-value">${c.politics.leader_inclination}</div></div>
      </div>
      <div style="margin-top:8px"><span class="kv-label">인접국가:</span> ${(c.geopolitics?.neighbors || []).join(", ") || "-"}</div>
      <div class="tag-list">${relTags}</div>
    </div>

    <div class="section-card">
      <h3>주요 산업 · 수출품 · 수입품 <span style="font-size:10px;color:var(--text-muted);text-transform:none">(클릭 시 담당 기업 출력)</span></h3>
      <div class="kv-label">주요 산업</div>
      <div class="tag-list">${renderTradeTags(c.industry_trade?.major_industries, "industry")}</div>
      <div class="kv-label" style="margin-top:8px">주요 수출품</div>
      <div class="tag-list">${renderTradeTags(c.industry_trade?.major_exports, "export", "ally")}</div>
      <div class="kv-label" style="margin-top:8px">주요 수입품</div>
      <div class="tag-list">${renderTradeTags(c.industry_trade?.major_imports, "import", "tense")}</div>
      ${tradeDrilldownHtml}
    </div>

    <div class="section-card knowhow-card">
      <h3>검증된 산업분석 노하우 (Macro & Value Chain)</h3>
      <div class="kv-item" style="margin-bottom:8px">
        <div class="kv-label">글로벌 밸류체인 역할</div>
        <div class="kv-value">${c.analysis_knowhow?.value_chain_role || "-"}</div>
      </div>
      <div class="kv-grid">
        <div class="kv-item"><div class="kv-label">금리 민감도</div><div class="kv-value">${c.analysis_knowhow?.macro_sensitivity?.interest_rate || "-"}</div></div>
        <div class="kv-item"><div class="kv-label">달러/환율 민감도</div><div class="kv-value">${c.analysis_knowhow?.macro_sensitivity?.fx_usd || "-"}</div></div>
        <div class="kv-item"><div class="kv-label">에너지/원자재</div><div class="kv-value">${c.analysis_knowhow?.macro_sensitivity?.energy_commodity || "-"}</div></div>
        <div class="kv-item"><div class="kv-label">지정학/관세</div><div class="kv-value">${c.analysis_knowhow?.macro_sensitivity?.geopolitical_tariff || "-"}</div></div>
      </div>
      <div class="kv-label" style="margin-top:8px">구조적 순풍 (Tailwinds)</div>
      <ul class="list-bullets">${(c.analysis_knowhow?.structural_tailwinds || []).map((x) => `<li>${x}</li>`).join("")}</ul>
      <div class="kv-label" style="margin-top:8px">핵심 리스크 (Key Risks)</div>
      <ul class="list-bullets">${(c.analysis_knowhow?.key_risks || []).map((x) => `<li>${x}</li>`).join("")}</ul>
    </div>

    <div class="section-card">
      <h3>소속 주요기업 (${(c.companies || []).length}개)</h3>
      ${companyCards || `<p style="color:var(--text-muted)">등록된 기업이 없습니다.</p>`}
    </div>
  `;

  if (!opts.skipNews) {
    loadNewsInto("news-box", c.name_en || c.name_ko, "country", c.iso_a2);
  }
}

function renderCompanyInspector(country, co) {
  const el = document.getElementById("inspector");
  const kh = co.analysis_knowhow || {};
  const forces = kh.porter_5_forces || {};
  const forceItems = [
    ["기존 경쟁 강도", forces.rivalry || 3],
    ["공급자 교섭력", forces.supplier_power || 3],
    ["구매자 교섭력", forces.buyer_power || 3],
    ["신규 진입 위협", forces.new_entrants || 3],
    ["대체재 위협", forces.substitutes || 3],
  ];

  const compTags = (co.competitors || [])
    .map((comp) => {
      const clickable = comp.company_id && getCompany(comp.company_id);
      return `<span class="tag rival ${clickable ? "clickable" : ""}"
        ${clickable ? `onclick="selectCompany('${comp.company_id}')"` : ""}
        title="${comp.note || ""}">${comp.name} (${comp.country_iso})</span>`;
    })
    .join("");

  el.innerHTML = `
    <div class="inspector-header">
      <div>
        <div class="inspector-title">${co.name_ko} <span class="ticker-mini">${co.ticker}</span></div>
        <div class="inspector-sub">
          <a href="#" onclick="selectAnyCountryByIso('${country.iso_a2}');return false;" style="color:var(--accent)">${country.name_ko}</a>
          · ${co.sector} · ${co.sub_industry || ""}
        </div>
      </div>
      <div class="inspector-actions">
        <button class="btn btn-secondary btn-sm" onclick="openCompanyModal('${country.iso_a2}', '${co.id}')">편집</button>
        <button class="btn btn-danger btn-sm" onclick="deleteCompany('${country.iso_a2}', '${co.id}')">삭제</button>
      </div>
    </div>

    <div class="section-card">
      <h3>최근 주요 뉴스 (신기술·국책과제·신제품 · 한국어 번역)</h3>
      <div id="news-box"></div>
    </div>

    <div class="section-card">
      <h3>기업 기본 프로파일 & 경쟁 구도</h3>
      <div class="kv-grid">
        <div class="kv-item"><div class="kv-label">글로벌 순위</div><div class="kv-value">${co.sector_rank_global || "-"}</div></div>
        <div class="kv-item"><div class="kv-label">국내 순위</div><div class="kv-value">${co.sector_rank_domestic || "-"}</div></div>
      </div>
      <div class="kv-label" style="margin-top:8px">주요 제품</div>
      <div class="tag-list">${(co.products || []).map((p) => `<span class="tag">${p}</span>`).join("")}</div>
      <div class="kv-label" style="margin-top:8px">주요 서비스</div>
      <div class="tag-list">${(co.services || []).map((s) => `<span class="tag partner">${s}</span>`).join("")}</div>
      <div class="kv-label" style="margin-top:8px">주요 경쟁사 (클릭 시 이동)</div>
      <div class="tag-list">${compTags || "-"}</div>
    </div>

    <div class="section-card knowhow-card">
      <h3>
        <span>경제적 해자 (Economic Moat)</span>
        <span class="moat-badge moat-${kh.moat?.rating || "Narrow"}">${kh.moat?.rating || "N/A"}</span>
      </h3>
      <div class="tag-list" style="margin-bottom:8px">${(kh.moat?.sources || []).map((s) => `<span class="tag">${s}</span>`).join("")}</div>
      <p style="line-height:1.45">${kh.moat?.summary || "-"}</p>
    </div>

    <div class="section-card knowhow-card">
      <h3>Porter's 5 Forces (1~5)</h3>
      ${forceItems
        .map(
          ([label, val]) => `
        <div class="force-row">
          <span>${label}</span>
          <div class="force-bar-bg"><div class="force-bar-fill" style="width:${(val / 5) * 100}%"></div></div>
          <span style="text-align:right;font-weight:700">${val}</span>
        </div>
      `
        )
        .join("")}
      <p style="margin-top:6px;color:var(--text-muted);font-size:11px">${forces.note || ""}</p>
    </div>

    <div class="section-card knowhow-card">
      <h3>밸류체인 · 재무 · 거시 민감도</h3>
      <div class="kv-grid">
        <div class="kv-item"><div class="kv-label">밸류체인 위치</div><div class="kv-value">${kh.value_chain?.position || "-"}</div></div>
        <div class="kv-item"><div class="kv-label">수출 비중</div><div class="kv-value">${kh.value_chain?.export_dependency_pct ?? "-"}%</div></div>
        <div class="kv-item"><div class="kv-label">핵심 공급사</div><div class="kv-value">${(kh.value_chain?.key_suppliers || []).join(", ") || "-"}</div></div>
        <div class="kv-item"><div class="kv-label">핵심 고객사</div><div class="kv-value">${(kh.value_chain?.key_customers || []).join(", ") || "-"}</div></div>
        <div class="kv-item"><div class="kv-label">가격결정력</div><div class="kv-value">${kh.financial_profile?.pricing_power || "-"}</div></div>
        <div class="kv-item"><div class="kv-label">M01_Scraper 연동</div><div class="kv-value">${kh.m01_scraper_refs?.tv_ticker || co.ticker}</div></div>
      </div>
      <div class="kv-label" style="margin-top:8px">상승 촉매 (Bull Catalysts)</div>
      <ul class="list-bullets">${(kh.catalysts_and_risks?.bull_catalysts || []).map((x) => `<li>${x}</li>`).join("")}</ul>
      <div class="kv-label" style="margin-top:8px">하방 리스크 (Bear Risks)</div>
      <ul class="list-bullets">${(kh.catalysts_and_risks?.bear_risks || []).map((x) => `<li>${x}</li>`).join("")}</ul>
    </div>
  `;

  loadNewsInto("news-box", country.iso_a2 === "KR" ? co.name_ko : co.name_en, "company", country.iso_a2);
}

// ---------- Visual Composer Modals (Add / Edit) ----------
function openModal(title, formHtml, onSubmit) {
  document.getElementById("modal-title").textContent = title;
  const form = document.getElementById("modal-form");
  form.innerHTML = formHtml;
  document.getElementById("modal-backdrop").classList.remove("hidden");
  form.onsubmit = async (e) => {
    e.preventDefault();
    await onSubmit(new FormData(form));
    closeModal();
  };
}

function closeModal() {
  document.getElementById("modal-backdrop").classList.add("hidden");
}

window.openCountryModal = function (iso) {
  const existing = iso ? getCountry(iso) : null;
  const c = existing || {
    iso_a2: "", iso_a3: "", name_ko: "", name_en: "", region: "Asia", coordinates: [37.5, 127.0],
    economy: { gdp_usd_trillion: 1.0, gdp_per_capita_usd: 30000, gdp_growth_pct: 2.0, currency: "USD", market_index: "", economic_tier: "" },
    science_tech: { tech_level_score: 75, rd_pct_of_gdp: 2.0, key_tech_domains: [], innovation_summary: "" },
    demographics: { population_million: 50, median_age: 40, labor_trend: "" },
    politics: { leader_name: "", leader_title: "", leader_inclination: "", political_stability_score: 75, policy_summary: "" },
    geopolitics: { neighbors: [], relations: [] },
    industry_trade: { major_industries: [], major_exports: [], major_imports: [] },
    analysis_knowhow: { value_chain_role: "", macro_sensitivity: {}, structural_tailwinds: [], key_risks: [], m01_scraper_refs: {} },
    companies: [],
  };

  const formHtml = `
    <div class="form-grid">
      <div class="form-field"><label>ISO 2자리 (예: KR)</label><input name="iso_a2" value="${c.iso_a2}" ${existing ? "readonly" : "required"} /></div>
      <div class="form-field"><label>국가명 (한글)</label><input name="name_ko" value="${c.name_ko}" required /></div>
      <div class="form-field"><label>국가명 (영문)</label><input name="name_en" value="${c.name_en}" required /></div>
      <div class="form-field"><label>권역 (Region)</label><input name="region" value="${c.region}" /></div>
      <div class="form-field"><label>위도 (Lat)</label><input type="number" step="0.1" name="lat" value="${c.coordinates[0]}" required /></div>
      <div class="form-field"><label>경도 (Lng)</label><input type="number" step="0.1" name="lng" value="${c.coordinates[1]}" required /></div>
      <div class="form-field"><label>GDP ($Trillion)</label><input type="number" step="0.01" name="gdp" value="${c.economy.gdp_usd_trillion}" /></div>
      <div class="form-field"><label>과학기술 점수 (0-100)</label><input type="number" name="tech" value="${c.science_tech.tech_level_score}" /></div>
      <div class="form-field"><label>정치 안정성 (0-100)</label><input type="number" name="stability" value="${c.politics.political_stability_score}" /></div>
      <div class="form-field"><label>인구 (백만명)</label><input type="number" step="0.1" name="pop" value="${c.demographics.population_million}" /></div>
      <div class="form-field full"><label>지도자 성향</label><input name="inclination" value="${c.politics.leader_inclination}" /></div>
      <div class="form-field full"><label>주요 산업 (쉼표 구분)</label><input name="industries" value="${(c.industry_trade.major_industries || []).join(", ")}" /></div>
      <div class="form-field full"><label>주요 수출품 (쉼표 구분)</label><input name="exports" value="${(c.industry_trade.major_exports || []).join(", ")}" /></div>
      <div class="form-field full"><label>주요 수입품 (쉼표 구분)</label><input name="imports" value="${(c.industry_trade.major_imports || []).join(", ")}" /></div>
      <div class="form-field full"><label>밸류체인 역할 (산업분석 노하우)</label><input name="vc_role" value="${c.analysis_knowhow.value_chain_role || ""}" /></div>
    </div>
    <div class="form-actions">
      <button type="button" class="btn btn-ghost" onclick="closeModal()">취소</button>
      <button type="submit" class="btn btn-primary">저장</button>
    </div>
  `;

  openModal(existing ? `${c.name_ko} 편집` : "새 국가 추가", formHtml, async (fd) => {
    const splitCsv = (v) => String(v || "").split(",").map((s) => s.trim()).filter(Boolean);
    c.iso_a2 = fd.get("iso_a2").toUpperCase();
    c.name_ko = fd.get("name_ko");
    c.name_en = fd.get("name_en");
    c.region = fd.get("region");
    c.coordinates = [parseFloat(fd.get("lat")), parseFloat(fd.get("lng"))];
    c.economy.gdp_usd_trillion = parseFloat(fd.get("gdp")) || 0;
    c.science_tech.tech_level_score = parseInt(fd.get("tech"), 10) || 0;
    c.politics.political_stability_score = parseInt(fd.get("stability"), 10) || 0;
    c.demographics.population_million = parseFloat(fd.get("pop")) || 0;
    c.politics.leader_inclination = fd.get("inclination");
    c.industry_trade.major_industries = splitCsv(fd.get("industries"));
    c.industry_trade.major_exports = splitCsv(fd.get("exports"));
    c.industry_trade.major_imports = splitCsv(fd.get("imports"));
    c.analysis_knowhow.value_chain_role = fd.get("vc_role");

    if (!existing) state.data.countries.push(c);
    await saveData();
    selectCountry(c.iso_a2);
  });
};

window.openCompanyModal = function (defaultIso, companyId) {
  const found = companyId ? getCompany(companyId) : null;
  const co = found ? found.company : {
    id: "", name_ko: "", name_en: "", ticker: "", tv_ticker: "",
    sector: "Information Technology", sub_industry: "",
    sector_rank_global: "", sector_rank_domestic: "",
    competitors: [], products: [], services: [],
    analysis_knowhow: {
      moat: { rating: "Narrow", sources: [], summary: "" },
      porter_5_forces: { rivalry: 3, supplier_power: 3, buyer_power: 3, new_entrants: 2, substitutes: 2, note: "" },
      value_chain: { position: "Midstream", key_suppliers: [], key_customers: [], export_dependency_pct: 50 },
      financial_profile: { pricing_power: "보통" },
      catalysts_and_risks: { bull_catalysts: [], bear_risks: [] },
      m01_scraper_refs: {},
    },
  };

  const countryOptions = state.data.countries
    .map((c) => `<option value="${c.iso_a2}" ${(found ? found.country.iso_a2 : defaultIso || "KR") === c.iso_a2 ? "selected" : ""}>${c.name_ko} (${c.iso_a2})</option>`)
    .join("");

  const formHtml = `
    <div class="form-grid">
      <div class="form-field"><label>소속 국가</label><select name="country_iso" ${found ? "disabled" : ""}>${countryOptions}</select></div>
      <div class="form-field"><label>티커 (예: 005930.KS, NVDA)</label><input name="ticker" value="${co.ticker}" required /></div>
      <div class="form-field"><label>기업명 (한글)</label><input name="name_ko" value="${co.name_ko}" required /></div>
      <div class="form-field"><label>기업명 (영문)</label><input name="name_en" value="${co.name_en}" required /></div>
      <div class="form-field"><label>산업분야 (Sector)</label><input name="sector" value="${co.sector}" required /></div>
      <div class="form-field"><label>해당분야 글로벌 순위</label><input name="rank_global" value="${co.sector_rank_global || ""}" /></div>
      <div class="form-field full"><label>주요 제품 (쉼표 구분)</label><input name="products" value="${(co.products || []).join(", ")}" /></div>
      <div class="form-field full"><label>주요 서비스 (쉼표 구분)</label><input name="services" value="${(co.services || []).join(", ")}" /></div>
      <div class="form-field"><label>경제적 해자 (Moat)</label>
        <select name="moat_rating">
          <option value="Wide" ${co.analysis_knowhow?.moat?.rating === "Wide" ? "selected" : ""}>Wide (넓음)</option>
          <option value="Narrow" ${co.analysis_knowhow?.moat?.rating === "Narrow" ? "selected" : ""}>Narrow (보통)</option>
          <option value="None" ${co.analysis_knowhow?.moat?.rating === "None" ? "selected" : ""}>None (없음)</option>
        </select>
      </div>
      <div class="form-field"><label>밸류체인 위치</label><input name="vc_pos" value="${co.analysis_knowhow?.value_chain?.position || ""}" /></div>
      <div class="form-field full"><label>해자 요약</label><input name="moat_summary" value="${co.analysis_knowhow?.moat?.summary || ""}" /></div>
      <div class="form-field full"><label>상승 촉매 (쉼표 구분)</label><input name="bull" value="${(co.analysis_knowhow?.catalysts_and_risks?.bull_catalysts || []).join(", ")}" /></div>
      <div class="form-field full"><label>하방 리스크 (쉼표 구분)</label><input name="bear" value="${(co.analysis_knowhow?.catalysts_and_risks?.bear_risks || []).join(", ")}" /></div>
    </div>
    <div class="form-actions">
      <button type="button" class="btn btn-ghost" onclick="closeModal()">취소</button>
      <button type="submit" class="btn btn-primary">저장</button>
    </div>
  `;

  openModal(found ? `${co.name_ko} 편집` : "새 주요기업 추가", formHtml, async (fd) => {
    const splitCsv = (v) => String(v || "").split(",").map((s) => s.trim()).filter(Boolean);
    const targetIso = found ? found.country.iso_a2 : fd.get("country_iso");
    const targetCountry = getCountry(targetIso);
    if (!targetCountry) return;

    co.name_ko = fd.get("name_ko");
    co.name_en = fd.get("name_en");
    co.ticker = fd.get("ticker");
    co.sector = fd.get("sector");
    co.sector_rank_global = fd.get("rank_global");
    co.products = splitCsv(fd.get("products"));
    co.services = splitCsv(fd.get("services"));
    co.analysis_knowhow.moat.rating = fd.get("moat_rating");
    co.analysis_knowhow.moat.summary = fd.get("moat_summary");
    co.analysis_knowhow.value_chain.position = fd.get("vc_pos");
    co.analysis_knowhow.catalysts_and_risks.bull_catalysts = splitCsv(fd.get("bull"));
    co.analysis_knowhow.catalysts_and_risks.bear_risks = splitCsv(fd.get("bear"));
    co.analysis_knowhow.m01_scraper_refs.yahoo_symbol = co.ticker;

    if (!found) {
      co.id = `${targetIso.toLowerCase()}_${co.name_en.toLowerCase().replace(/[^a-z0-9]+/g, "_")}`;
      targetCountry.companies.push(co);
    }
    await saveData();
    selectCompany(co.id);
  });
};

window.deleteCompany = async function (iso, companyId) {
  if (!confirm("이 기업을 삭제하시겠습니까?")) return;
  const c = getCountry(iso);
  if (!c) return;
  c.companies = c.companies.filter((co) => co.id !== companyId);
  await saveData();
  selectCountry(iso);
};

// ---------- Event Listeners & Boot ----------
document.getElementById("metric-select").addEventListener("change", (e) => {
  state.metric = e.target.value;
  renderMap();
});
document.getElementById("toggle-arcs").addEventListener("change", (e) => {
  state.showArcs = e.target.checked;
  renderMap();
});
document.getElementById("search-input").addEventListener("input", (e) => {
  state.search = e.target.value;
  renderHierarchyTree();
});
document.getElementById("btn-add-country").addEventListener("click", () => openCountryModal(null));
document.getElementById("btn-add-company").addEventListener("click", () => openCompanyModal(state.selectedCountryIso || "KR", null));
document.getElementById("modal-close").addEventListener("click", closeModal);
document.getElementById("btn-export-json").addEventListener("click", () => {
  const blob = new Blob([JSON.stringify(state.data, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "sm01_geographic_world_data.json";
  a.click();
});
document.getElementById("btn-zoom-in").addEventListener("click", () => state.svg.transition().duration(250).call(state.zoomBehavior.scaleBy, 1.4));
document.getElementById("btn-zoom-out").addEventListener("click", () => state.svg.transition().duration(250).call(state.zoomBehavior.scaleBy, 0.7));
document.getElementById("btn-zoom-reset").addEventListener("click", () => {
  state.svg.transition().duration(300).call(state.zoomBehavior.transform, d3.zoomIdentity);
  resetToOverview();
});

(async function boot() {
  await loadData();
  await initMap();
  renderHierarchyTree();
  resetToOverview();
})();
