// Draws the dashboards on the workspaces. All figures, and what a click on them opens, come from cockpit.api.get.
import { ICONS } from "./icons";

const PALETTE = ["var(--a1)", "#a78bfa", "#34d399", "#fbbf24", "#fb7185", "#60a5fa", "#f472b6", "#2dd4bf", "#c084fc", "#facc15"];
const CHANGE_SHOWN = 5 * 60 * 1000; // how long a tile says by how much it changed
const boot = () => frappe.boot.cockpit || {};
const esc = (v) => frappe.utils.escape_html(String(v ?? ""));
const css = (v) => (/^(#[0-9a-f]{3,8}|var\(--[\w-]+\))$/i.test(v || "") ? v : "");
const colour = (item, i) => css(item.color) || PALETTE[i % PALETTE.length];
const kept = {
	get(key, other) {
		try {
			return localStorage.getItem(`cockpit.${key}`) ?? other;
		} catch {
			return other;
		}
	},
	set(key, value) {
		try {
			localStorage.setItem(`cockpit.${key}`, value);
		} catch {
			// a private window: the choice lasts until the page is closed
		}
		window.dispatchEvent(new CustomEvent("cockpit", { detail: key }));
	},
};
const month_date = (m) => new Date(`${m}-01T00:00:00`);
const month_short = (m) => month_date(m).toLocaleString(lang(), { month: "short" }) + (m.endsWith("-01") ? ` '${m.slice(2, 4)}` : "");
const month_long = (m) => month_date(m).toLocaleString(lang(), { month: "long", year: "numeric" });
const month_end = (m) => {
	const [y, n] = m.split("-").map(Number);
	return `${m}-${new Date(y, n, 0).getDate()}`;
};
const lang = () => (frappe.boot.lang || "en").replace("_", "-");
const clock = (more) => new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", ...more });

class Dashboard {
	constructor(root, key) {
		this.key = key;
		this.root = root;
		this.host = root.host || root;
		this.host.classList.add("cockpit-host");
		this.el = root.querySelector(".tb");
		this.every = (boot().refresh || 60) * 1000;
		this.routes = [];
		this.values = {};
		this.changes = {};
		this.at = 0;
		if (css(boot().accent)) this.el.style.setProperty("--accent", boot().accent);
		this.start();
	}

	$(selector) {
		return this.root.querySelector(selector);
	}

	async start() {
		const style = Object.assign(document.createElement("link"), {
			rel: "stylesheet",
			href: frappe.assets.bundled_asset("cockpit_board.bundle.css"),
		});
		this.el.style.visibility = "hidden";
		const ready = new Promise((done) => (style.onload = style.onerror = done));
		this.root.prepend(style);
		await ready;
		this.theme();
		this.el.style.visibility = "";
		this.$(".wait").textContent = __("Loading dashboard…");
		this.listen();
		await this.load();
	}

	listen() {
		this.off = new AbortController();
		const { signal } = this.off;
		this.el.addEventListener("click", (e) => this.click(e), { signal });
		this.el.addEventListener(
			"keydown",
			(e) => {
				if ((e.key === "Enter" || e.key === " ") && e.target.matches("[data-to]")) {
					e.preventDefault();
					this.click(e);
				}
			},
			{ signal }
		);
		this.el.addEventListener("change", (e) => e.target.matches(".co") && kept.set("company", e.target.value), { signal });
		window.addEventListener(
			"cockpit",
			({ detail }) => {
				if (detail === "theme") this.theme();
				if (detail === "auto") this.status();
				if (detail === "company" && this.data) this.load();
			},
			{ signal }
		);
		document.addEventListener("visibilitychange", () => this.tick(), { signal });
		this.watch = new MutationObserver(() => this.theme());
		this.watch.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
		this.size = new ResizeObserver(() => {
			clearTimeout(this.sizing);
			this.sizing = setTimeout(() => this.data && this.resize(), 120);
		});
		this.size.observe(this.el);
		this.timer = setInterval(() => this.tick(), 1000);
	}

	tick() {
		if (!this.host.isConnected) {
			clearInterval(this.timer);
			this.off.abort();
			this.watch.disconnect();
			this.size.disconnect();
			return;
		}
		if (!this.at || this.busy) return;
		const left = this.every - (Date.now() - this.at);
		this.ring(left);
		if (left <= 0 && !this.paused && !document.hidden && this.host.getClientRects().length) this.load();
	}

	get paused() {
		return kept.get("auto", "on") === "off";
	}

	theme() {
		const choice = kept.get("theme", boot().theme || "auto");
		const desk = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
		this.el.dataset.th = choice === "auto" ? desk : choice;
		for (const b of this.root.querySelectorAll("[data-theme-choice]")) {
			const on = b.dataset.themeChoice === choice;
			b.classList.toggle("on", on);
			b.setAttribute("aria-pressed", on);
		}
	}

	async load() {
		const turn = (this.turn = (this.turn || 0) + 1);
		this.busy = true;
		this.el.classList.add("busy");
		let data;
		try {
			data = await this.ask();
			this.failed = false;
		} catch {
			this.failed = true;
		}
		if (turn !== this.turn) return; // another company was chosen meanwhile
		this.busy = false;
		this.el.classList.remove("busy");
		this.at = Date.now();
		if (this.failed) {
			if (this.data) return this.status(); // the last figures stay, with their time
			this.el.innerHTML = `<div class="wait">${esc(__("The figures could not be loaded."))} <button type="button" class="ib" data-do="refresh">${esc(__("Try again"))}</button></div>`;
			return;
		}
		if (!data) return this.host.closest(".widget")?.classList.add("hidden");
		const same = this.data && this.data.company === data.company;
		if (!same) [this.values, this.changes] = [{}, {}];
		this.data = data;
		this.draw(Boolean(same));
	}

	async ask() {
		// not frappe.call: a figure that fails every minute must not open a message every minute
		const response = await fetch("/api/method/cockpit.api.get", {
			method: "POST",
			headers: { "Content-Type": "application/json", Accept: "application/json", "X-Frappe-CSRF-Token": frappe.csrf_token },
			body: JSON.stringify({ key: this.key, company: kept.get("company", "") || null }),
		});
		if (!response.ok) throw new Error(response.status);
		return (await response.json()).message;
	}

	click(e) {
		const doing = e.target.closest("[data-do]");
		if (doing?.dataset.do === "refresh") return this.load();
		if (doing?.dataset.do === "auto") return kept.set("auto", this.paused ? "on" : "off");
		if (doing?.dataset.do === "settings") return frappe.set_route("cockpit-dashboard");
		const theme = e.target.closest("[data-theme-choice]");
		if (theme) return kept.set("theme", theme.dataset.themeChoice);
		const to = e.target.closest("[data-to]");
		if (to) this.open(this.routes[to.dataset.to]);
	}

	open(route) {
		if (!route) return;
		if (route.page) return frappe.set_route(route.page);
		if (route.form) return frappe.set_route("Form", ...route.form);
		// without a filter the list would come back with the ones it was left with
		const filters = Object.keys(route.filters || {}).length ? route.filters : { name: ["is", "set"] };
		frappe.route_options = { ...filters };
		frappe.set_route("List", route.doctype, "List");
	}

	// the attributes of something that opens a list; `flat` when there is nothing to open
	to(route, classes = "") {
		if (!route) return `class="${classes} flat"`;
		return `class="${classes}" role="button" tabindex="0" data-to="${this.routes.push(route) - 1}"`;
	}

	number(value, fmt, full) {
		if (value === null || value === undefined) return "–";
		const v = Number(value) || 0;
		const currency = this.data.currency;
		const locale = currency === "INR" ? "en-IN" : "en-US";
		if (fmt === "pct") return `${v.toFixed(v % 1 ? 1 : 0)}%`;
		if (fmt === "score") return v.toFixed(2);
		if (fmt === "days") return __("{0} d", [v.toFixed(v % 1 ? 1 : 0)]);
		const short = !full && Math.abs(v) >= 10000;
		const options = { maximumFractionDigits: short ? 1 : fmt === "money" ? 0 : v % 1 ? 1 : 0 };
		if (short) options.notation = "compact";
		if (fmt === "money" && currency) Object.assign(options, { style: "currency", currency, minimumFractionDigits: 0 });
		const text = new Intl.NumberFormat(locale, options).format(v);
		return fmt === "hours" ? __("{0} h", [text]) : text;
	}

	draw(quiet) {
		const d = this.data;
		this.routes = [];
		this.trends = [];
		if (!quiet || !this.$(".hd")) this.shell();
		this.$(".ttl").textContent = d.title;
		this.$(".sub").textContent = d.subtitle || "";
		this.$(".day").textContent = new Date().toLocaleDateString(lang(), { weekday: "short", day: "numeric", month: "short", year: "numeric" });
		this.$(".link").innerHTML = d.link ? `<span ${this.to(d.link, "chip va")}>${esc(d.link.label)} →</span>` : "";
		this.company();
		this.$(".warn").hidden = !d.warning;
		this.$(".warn").textContent = d.warning || "";
		this.kpis(quiet);
		const top = [d.trend, d.donut].filter(Boolean);
		const n = d.panels.length;
		this.$(".body").innerHTML =
			(top.length ? `<div class="gr ${top.length < 2 ? "one" : ""}">${top.map((p) => this.panel(p, quiet)).join("")}</div>` : "") +
			(n ? `<div class="gr2" style="--n:${n === 4 ? 2 : Math.min(n, 3)}">${d.panels.map((p) => this.panel(p, quiet)).join("")}</div>` : "");
		this.trends.forEach((p, i) => this.plot(this.root.querySelectorAll(".ch")[i], p, !quiet));
		this.donuts();
		if (!quiet) setTimeout(() => this.root.querySelectorAll(".bf").forEach((b) => (b.style.width = `${b.dataset.w}%`)), 60);
		this.updated = clock({ second: "2-digit" });
		this.theme();
		this.status();
		this.ring(this.every);
	}

	shell() {
		const svg = (name) => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[name]}</svg>`;
		const themes = [
			["auto", __("Auto")],
			["light", __("Light")],
			["dark", __("Dark")],
		];
		this.el.innerHTML = `
			<div class="hd"><div class="hl"><div class="ttl" role="heading" aria-level="2"></div><div class="sub"></div>
				<div class="meta"><span class="chip day"></span><span class="link"></span></div></div>
			<div class="ctl"><div class="live"><span class="dot"></span><span class="st"></span><span class="sep">·</span><span class="ut"></span></div>
				<div class="btns"><select class="ib co" aria-label="${esc(__("Company"))}"></select>
					<button type="button" class="ib rf" data-do="refresh" title="${esc(__("Refresh now"))}" aria-label="${esc(__("Refresh now"))}"><svg viewBox="0 0 36 36" aria-hidden="true"><circle class="rg0" cx="18" cy="18" r="15"/><circle class="rg" cx="18" cy="18" r="15"/><path class="ri" d="M24 18a6 6 0 1 1-1.8-4.3M22.6 10.6v3.4h-3.4"/></svg><span class="nx"></span></button>
					<button type="button" class="ib ap" data-do="auto"></button>
					<div class="seg" role="group" aria-label="${esc(__("Theme"))}">${themes.map(([v, l]) => `<button type="button" data-theme-choice="${v}">${esc(l)}</button>`).join("")}</div>
					${boot().manager ? `<button type="button" class="ib" data-do="settings" title="${esc(__("Dashboards: where and for whom"))}" aria-label="${esc(__("Dashboard settings"))}">${svg("gear")}</button>` : ""}
				</div></div></div>
			<div class="warn" hidden></div><div class="kp"></div><div class="body"></div>
			<div class="ft">${esc(__("Updates by itself · rests while it is off screen · tap a figure to open its records"))}</div>`;
	}

	company() {
		const select = this.$(".co");
		const { companies, company } = this.data;
		select.innerHTML = companies.map((c) => `<option value="${esc(c.name)}">${esc(c.abbr || c.name)}</option>`).join("");
		select.value = company || "";
		select.title = company === "__all__" ? "" : company || "";
		select.style.display = companies.length > 1 ? "" : "none";
	}

	status() {
		if (!this.$(".hd")) return;
		this.el.classList.toggle("off", Boolean(this.failed));
		this.el.classList.toggle("paused", this.paused);
		this.$(".st").textContent = this.failed ? __("No connection · last figures") : this.paused ? __("Paused") : __("Live");
		this.$(".ut").textContent = __("Updated {0}", [this.updated]);
		this.$(".ap").innerHTML = this.paused
			? `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5l11 7-11 7z" fill="currentColor"/></svg>${esc(__("Resume"))}`
			: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5v14M15 5v14" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/></svg>${esc(__("Pause"))}`;
		this.ring(this.every - (Date.now() - this.at));
	}

	ring(left) {
		const ring = this.$(".rg");
		if (!ring) return;
		const round = 2 * Math.PI * 15;
		ring.style.strokeDasharray = round;
		ring.style.strokeDashoffset = this.paused ? round : round * (1 - Math.max(left, 0) / this.every);
		this.$(".nx").textContent = this.paused ? __("Off") : `${Math.max(Math.ceil(left / 1000), 0)}s`;
	}

	// the figures

	kpis(quiet) {
		const box = this.$(".kp");
		box.innerHTML = this.data.kpis
			.map((k, i) => {
				const spark = k.spark ? this.spark(k.spark, colour(k, i)) : "";
				return `<div ${this.to(k.route, `t ${quiet ? "" : "in"}`)} style="--c:${colour(k, i)};animation-delay:${i * 60}ms">
					<div class="tl"><span class="ic"><svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[k.icon] || ICONS.chart}</svg></span><span class="lb">${esc(k.label)}</span><span class="bd"></span></div>
					<div class="tv" title="${esc(this.number(k.value, k.fmt, true))}">${esc(this.number(k.value, k.fmt))}</div>
					<div class="tf"><span class="ts">${k.note ? esc(k.note) : this.change(k)}</span><span class="spk">${spark}</span></div></div>`;
			})
			.join("");
		this.data.kpis.forEach((k, i) => {
			const tile = box.children[i];
			const old = this.values[k.label];
			if (old === undefined) this.count(tile.querySelector(".tv"), 0, k, 1100);
			else if (Math.abs(old - k.value) > 1e-6) {
				this.count(tile.querySelector(".tv"), old, k, 800);
				const text = (k.value > old ? "+" : "−") + this.number(Math.abs(k.value - old), k.fmt);
				this.changes[k.label] = { text, title: __("Changed at {0}", [clock()]), at: Date.now() };
				tile.classList.add("chg");
			}
			const change = this.changes[k.label];
			if (change && Date.now() - change.at < CHANGE_SHOWN) {
				const badge = tile.querySelector(".bd");
				badge.textContent = change.text;
				badge.title = change.title;
				badge.classList.add("on");
			}
			this.values[k.label] = k.value;
		});
		this.balance();
	}

	// the last whole month against the one before it
	change(k) {
		if (!k.spark) return "";
		const [before, last] = k.spark.slice(-3, -1);
		const months = k.route && this.months();
		if (!before || !months) return "";
		const pct = ((last - before) / Math.abs(before)) * 100;
		return `<span class="${pct >= 0 ? "up" : "dn"}">${pct >= 0 ? "▲" : "▼"} ${Math.abs(pct).toFixed(0)}%</span> ${esc(__("{0} vs {1}", [months[1], months[0]]))}`;
	}

	months() {
		const now = new Date();
		return [2, 1].map((n) => new Date(now.getFullYear(), now.getMonth() - n, 1).toLocaleString(lang(), { month: "short" }));
	}

	count(el, from, k, time) {
		if (document.hidden || matchMedia("(prefers-reduced-motion: reduce)").matches || from === k.value) return;
		const began = performance.now();
		const step = (now) => {
			if (!el.isConnected) return;
			const p = Math.min(1, (now - began) / time);
			const value = from + (k.value - from) * (1 - (1 - p) ** 3);
			el.textContent = this.number(p < 1 && (k.fmt === "num" || k.fmt === "money") && !(k.value % 1) ? Math.round(value) : p < 1 ? value : k.value, k.fmt);
			if (p < 1) requestAnimationFrame(step);
		};
		requestAnimationFrame(step);
	}

	// as many tiles in a row as fit, without one left alone in the last row
	balance() {
		const box = this.$(".kp");
		const n = box.children.length;
		if (!n) return;
		const small = box.clientWidth < 560;
		const gap = small ? 8 : 12;
		const fit = Math.max(1, Math.floor((box.clientWidth + gap) / ((small ? 130 : 158) + gap)));
		box.style.gridTemplateColumns = `repeat(${fit >= n ? n : Math.ceil(n / Math.ceil(n / fit))}, minmax(0, 1fr))`;
	}

	spark(values, col) {
		const [w, h] = [78, 26];
		const max = Math.max(...values, 1);
		const min = Math.min(...values, 0);
		const line = values.map((v, i) => `${i ? "L" : "M"}${((i * w) / (values.length - 1 || 1)).toFixed(1)} ${(h - 2 - ((v - min) / (max - min || 1)) * (h - 4)).toFixed(1)}`).join(" ");
		const id = frappe.utils.get_random(6);
		return `<svg class="sp" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="${col}" stop-opacity=".45"/><stop offset="1" stop-color="${col}" stop-opacity="0"/></linearGradient></defs><path d="${line} L${w} ${h} L0 ${h} Z" fill="url(#${id})"/><path d="${line}" fill="none" stroke="${col}" stroke-width="1.6" vector-effect="non-scaling-stroke"/></svg>`;
	}

	// the panels

	panel(p, quiet) {
		const empty = `<div class="em">${esc(p.empty || __("Nothing yet."))}</div>`;
		const nothing = p.kind === "trend" ? false : !p.items.length;
		return `<section class="p"><div class="ph"><span class="pt" role="heading" aria-level="3">${esc(p.title)}</span>${this[`${p.kind}_head`]?.(p) || ""}</div>${nothing ? empty : this[p.kind](p, quiet)}</section>`;
	}

	trend_head(p) {
		return `<span class="lg">${p.series.map((s, i) => `<span><i style="background:${colour(s, i)}"></i>${esc(s.name)}</span>`).join("")}</span>`;
	}

	trend(p) {
		this.trends.push(p);
		const n = p.months.length;
		const sums = p.series
			.map((s, i) => {
				const total = s.values.reduce((a, b) => a + b, 0);
				const best = s.values.indexOf(Math.max(...s.values));
				const [last, now] = s.values.slice(-2);
				const cell = (label, value) => `<div><span>${esc(label)}</span><b>${esc(value)}</b></div>`;
				return `<div class="sm"><div class="smh"><i style="background:${colour(s, i)}"></i>${esc(s.name)}</div><div class="smg">
					${cell(__("{0} months", [n]), this.number(total, p.fmt))}${cell(__("Last month"), this.number(last, p.fmt))}
					${cell(__("Best month"), s.values[best] > 0 ? month_short(p.months[best]) : "–")}${cell(__("This month"), this.number(now, p.fmt))}</div></div>`;
			})
			.join("");
		return `<div class="ch"></div><div class="smr">${sums}</div>`;
	}

	plot(box, p, animate) {
		const W = Math.max(280, Math.round(box.clientWidth || 640));
		p.width = W;
		const small = W < 520;
		const [H, left, right, top, bottom] = [small ? 200 : 240, small ? 46 : 58, 12, 14, 26];
		const n = p.months.length;
		const bars = p.series.filter((s) => s.bars);
		const slot = (W - left - right) / (bars.length ? n : n - 1 || 1);
		const all = p.series.flatMap((s) => s.values);
		const round = (v) => {
			const ten = 10 ** Math.floor(Math.log10(v));
			return ten * [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find((s) => ten * s >= v);
		};
		const most = Math.max(...all, 0);
		// small counts get whole numbers on the axis: no half of a person
		const max = most <= 20 && all.every((v) => v % 1 === 0) ? Math.ceil(Math.max(most, 1) / 4) * 4 : round(Math.max(most, 1));
		const min = Math.min(...all) < 0 ? -round(-Math.min(...all)) : 0; // credit notes can make a month negative
		const x = (i) => left + (bars.length ? i + 0.5 : i) * slot;
		const y = (v) => top + (H - top - bottom) * (1 - (v - min) / (max - min));
		const steps = 4;
		let grid = "";
		for (let i = 0; i <= steps; i++) {
			const v = min + ((max - min) * i) / steps;
			grid += `<line class="gl" x1="${left}" x2="${W - right}" y1="${y(v)}" y2="${y(v)}"/><text class="ax" x="${left - 8}" y="${y(v) + 4}" text-anchor="end">${esc(this.number(v, p.fmt === "money" ? "num" : p.fmt))}</text>`;
		}
		const every = Math.max(1, Math.ceil(n / Math.max(2, Math.floor((W - left - right) / 46))));
		p.months.forEach((m, i) => {
			if ((n - 1 - i) % every === 0) grid += `<text class="ax" x="${x(i)}" y="${H - 8}" text-anchor="middle">${esc(month_short(m))}</text>`;
		});
		let defs = "";
		let marks = "";
		p.series.forEach((s, si) => {
			const col = colour(s, si);
			const id = frappe.utils.get_random(6);
			defs += `<linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="${col}" stop-opacity="${s.bars ? 0.75 : 0.35}"/><stop offset="1" stop-color="${col}" stop-opacity="${s.bars ? 0.25 : 0}"/></linearGradient>`;
			if (s.bars) {
				const wide = Math.min((slot * 0.66) / bars.length, 44);
				const from = -(wide * bars.length) / 2 + bars.indexOf(s) * wide;
				s.values.forEach((v, i) => {
					if (!v) return;
					const [a, b] = [Math.min(y(v), y(0)), Math.abs(y(0) - y(v))];
					marks += `<rect ${animate ? `class="gb" style="animation-delay:${i * 25}ms"` : ""} x="${x(i) + from}" y="${a}" width="${Math.max(1, wide - 2)}" height="${b}" rx="3" fill="url(#${id})" stroke="${col}" stroke-opacity=".8"/>`;
				});
				return;
			}
			const at = s.values.map((v, i) => [x(i), y(v)]);
			const line = at.reduce((path, [px, py], i) => {
				if (!i) return `M${px} ${py}`;
				const [qx, qy] = at[i - 1];
				return `${path} C${(qx + px) / 2} ${qy} ${(qx + px) / 2} ${py} ${px} ${py}`;
			}, "");
			marks += `<path ${animate ? 'class="in"' : ""} d="${line} L${x(n - 1)} ${y(0)} L${x(0)} ${y(0)} Z" fill="url(#${id})"/><path class="ln ${animate ? "draw" : ""}" d="${line}" fill="none" stroke="${col}" stroke-width="2.4" style="--g:${col}"/>`;
			marks += at.map(([px, py]) => `<circle class="pnt" cx="${px}" cy="${py}" r="${small ? 2.2 : 2.8}" stroke="${col}" stroke-width="1.6"/>`).join("");
		});
		box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(p.title)}"><defs>${defs}</defs>${grid}${marks}<line class="vl" y1="${top}" y2="${H - bottom}" opacity="0"/><rect class="ov" x="${left}" y="${top}" width="${W - left - right}" height="${H - top - bottom}" fill="transparent"/></svg><div class="tip"></div>`;
		this.hover(box, p, { W, H, left, slot, x, y, n, bars: bars.length });
	}

	hover(box, p, { W, H, left, slot, x, y, n, bars }) {
		const [svg, tip, rule, over] = ["svg", ".tip", ".vl", ".ov"].map((s) => box.querySelector(s));
		let touch = false;
		const place = (e) => {
			const r = svg.getBoundingClientRect();
			const at = ((e.clientX - r.left) * W) / r.width - left;
			return [Math.max(0, Math.min(n - 1, bars ? Math.floor(at / slot) : Math.round(at / slot))), ((e.clientY - r.top) * H) / r.height, r];
		};
		const show = (e) => {
			const [i, , r] = place(e);
			tip.innerHTML = `<b>${esc(month_long(p.months[i]))}</b><br>${p.series.map((s, si) => `<span style="color:${colour(s, si)}">●</span> ${esc(s.name)}: <b>${esc(this.number(s.values[i], p.fmt, true))}</b>`).join("<br>")}`;
			const at = (x(i) * r.width) / W;
			const wide = tip.offsetWidth;
			tip.style.left = `${at + 14 + wide > r.width ? Math.max(0, at - wide - 14) : at + 14}px`;
			tip.style.top = "6px";
			tip.style.opacity = 1;
			rule.setAttribute("x1", x(i));
			rule.setAttribute("x2", x(i));
			rule.setAttribute("opacity", 1);
		};
		over.style.cursor = "pointer";
		over.addEventListener("pointermove", show);
		over.addEventListener("pointerdown", (e) => {
			touch = e.pointerType !== "mouse"; // a finger reads the figures, a mouse opens them
			show(e);
		});
		over.addEventListener("pointerleave", () => {
			tip.style.opacity = 0;
			rule.setAttribute("opacity", 0);
		});
		over.addEventListener("click", (e) => {
			if (touch) return;
			const [i, high] = place(e);
			const with_value = p.series.filter((s) => s.values[i]);
			if (!with_value.length) return;
			const near = with_value.reduce((a, b) => (Math.abs(y(b.values[i]) - high) < Math.abs(y(a.values[i]) - high) ? b : a));
			const month = p.months[i];
			this.open({ doctype: near.route.doctype, filters: { ...near.route.filters, [near.date]: ["between", [`${month}-01`, month_end(month)]] } });
		});
	}

	resize() {
		this.balance();
		this.trends.forEach((p, i) => {
			const box = this.root.querySelectorAll(".ch")[i];
			if (box?.clientWidth && Math.abs(box.clientWidth - p.width) > 8) this.plot(box, p, false);
		});
	}

	donut(p, quiet) {
		const total = p.items.reduce((a, i) => a + i.value, 0);
		const whole = p.items.reduce((a, i) => a + Math.max(i.value, 0), 0) || 1;
		const round = 2 * Math.PI * 58;
		let gone = 0;
		const parts = p.items
			.map((item, i) => {
				const share = (Math.max(item.value, 0) / whole) * round;
				const long = Math.max(share - (p.items.length > 1 ? 2 : 0), 0.1);
				const grow = quiet ? "" : `<animate attributeName="stroke-dasharray" from="0 ${round}" to="${long} ${round - long}" dur="1s" fill="freeze"/>`;
				const out = `<circle class="sg" data-i="${i}" cx="75" cy="75" r="58" fill="none" stroke="${colour(item, i)}" stroke-width="16" stroke-dasharray="${long} ${round - long}" stroke-dashoffset="${-gone}" transform="rotate(-90 75 75)" style="--g:${colour(item, i)}">${grow}</circle>`;
				gone += share;
				return out;
			})
			.join("");
		const rows = p.items
			.map((item, i) => {
				const pct = (item.value / (total || 1)) * 100;
				return `<div ${this.to(item.route)} data-i="${i}"><i style="background:${colour(item, i)}"></i><span title="${esc(item.label)}">${esc(item.label)}</span><b>${esc(this.number(item.value, p.fmt))}</b><em>${pct.toFixed(pct && pct < 1 ? 1 : 0)}%</em></div>`;
			})
			.join("");
		return `<div class="dw" data-center="${esc(p.center)}" data-total="${esc(this.number(total, p.fmt))}"><svg viewBox="0 0 150 150" role="img" aria-label="${esc(p.title)}"><circle cx="75" cy="75" r="58" fill="none" stroke="var(--track)" stroke-width="16"/>${parts}<text class="dtv" x="75" y="73" text-anchor="middle">${esc(this.number(total, p.fmt))}</text><text class="dtl" x="75" y="90" text-anchor="middle">${esc(p.center)}</text></svg><div class="dl">${rows}</div></div>`;
	}

	// pointing at a slice or its name shows that figure in the middle
	donuts() {
		for (const box of this.root.querySelectorAll(".dw")) {
			const rows = [...box.querySelectorAll(".dl > div")];
			const slices = [...box.querySelectorAll(".sg")];
			const light = (i) => {
				slices.forEach((s) => (s.style.opacity = i === null || s.dataset.i === i ? 1 : 0.22));
				rows.forEach((r) => r.classList.toggle("hi", r.dataset.i === i));
				const row = i === null ? null : rows[i];
				const label = row ? row.querySelector("span").textContent : box.dataset.center;
				box.querySelector(".dtv").textContent = row ? row.querySelector("b").textContent : box.dataset.total;
				box.querySelector(".dtl").textContent = label.length > 16 ? `${label.slice(0, 15)}…` : label;
			};
			for (const el of [...rows, ...slices]) {
				el.addEventListener("pointerenter", () => light(el.dataset.i));
				el.addEventListener("pointerleave", () => light(null));
			}
			slices.forEach((s) => s.addEventListener("click", () => rows[s.dataset.i].click()));
		}
	}

	bars_head(p) {
		if (!p.items.length) return "";
		return `<span class="pn">${esc(p.items.length < p.count ? __("Top {0} of {1}", [p.items.length, p.count]) : __("{0} in all", [p.count]))}</span>`;
	}

	bars(p, quiet) {
		const max = Math.max(...p.items.map((i) => i.value), 0) || 1;
		return `<div class="br">${p.items
			.map((item, i) => {
				const width = Math.max(0, (item.value / max) * 100).toFixed(1);
				const share = p.total > 0 && p.fmt !== "pct" ? `<small>${((item.value / p.total) * 100).toFixed(0)}%</small>` : "";
				return `<div ${this.to(item.route, "bi")} title="${esc(item.label)}: ${esc(this.number(item.value, p.fmt, true))}"><div class="bl"><span><em>${i + 1}</em>${esc(item.label)}</span><b>${esc(this.number(item.value, p.fmt))}${share}</b></div><div class="bt"><div class="bf" data-w="${width}" style="width:${quiet ? width : 0}%;background:linear-gradient(90deg,${PALETTE[i % PALETTE.length]},${PALETTE[(i + 1) % PALETTE.length]})"></div></div></div>`;
			})
			.join("")}</div>`;
	}

	rows_head(p) {
		if (!p.items.length) return "";
		const all = p.route ? `<span ${this.to(p.route, "va")}>${esc(__("View all"))} →</span>` : "";
		return `<span class="pn"><span>${esc(__("{0} of {1}", [p.items.length, p.count.toLocaleString()]))}</span>${all}</span>`;
	}

	rows(p, quiet) {
		return `<div class="ls">${p.items
			.map((r, i) => {
				const value = r.value === undefined ? r.text || "" : this.number(r.value, "money", true);
				return `<div ${this.to(r.route, `lr ${quiet ? "" : "in"}`)} style="animation-delay:${i * 50}ms"><div><div class="l1">${esc(r.line1)}</div><div class="l2">${esc(r.line2)}</div></div><div class="lv">${esc(value)}${r.pill ? `<br><span class="pill">${esc(r.pill)}</span>` : ""}</div></div>`;
			})
			.join("")}</div>`;
	}

	table(p) {
		const cell = (v) => `<td>${esc(typeof v === "number" ? this.number(v, p.fmt, true) : v)}</td>`;
		return `<div class="scroll"><table><thead><tr>${p.columns.map((c) => `<th scope="col">${esc(c)}</th>`).join("")}</tr></thead><tbody>${p.items.map((r) => `<tr>${r.map(cell).join("")}</tr>`).join("")}</tbody></table></div>`;
	}
}

window.cockpit = { mount: (root, key) => new Dashboard(root, key) };
