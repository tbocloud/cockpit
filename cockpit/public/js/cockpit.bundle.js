// Draws the dashboards on the workspaces. All figures, and what a click on them opens, come from cockpit.api.get.
import { alert_form } from "./alert_form";
import { change } from "./change";
import { ICONS } from "./icons";
import { against } from "./target";
import { target_form } from "./target_form";
import { visit } from "./visit";

// the colours of the desk, which follow its theme
const PALETTE = ["blue", "green", "amber", "violet", "pink", "teal", "orange", "cyan", "purple", "red"].map((c) => `var(--${c}-500)`);
// the first colours of Cockpit, which other apps still send
const RETIRED = {
	"#22d3ee": "cyan",
	"#a78bfa": "violet",
	"#34d399": "green",
	"#fbbf24": "amber",
	"#fb7185": "red",
	"#60a5fa": "blue",
	"#f472b6": "pink",
	"#2dd4bf": "teal",
	"#c084fc": "purple",
	"#64748b": "gray",
};
const CHANGE_SHOWN = 5 * 60 * 1000; // how long a tile says by how much it changed
const boot = () => frappe.boot.cockpit || {};
const esc = (v) => frappe.utils.escape_html(String(v ?? ""));
const css = (v) => (RETIRED[v] ? `var(--${RETIRED[v]}-500)` : /^(#[0-9a-f]{3,8}|var\(--[\w-]+\))$/i.test(v || "") ? v : "");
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
const date_long = (d) => new Date(`${d}T00:00:00`).toLocaleDateString(lang(), { day: "numeric", month: "short", year: "numeric" });
const lang = () => (frappe.boot.lang || "en").replace("_", "-");
// the time so many seconds ago: the age comes from the server, whose clock may differ
const clock = (age = 0, more) => new Date(Date.now() - age * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", ...more });

// where a message leads to; it arrives in the address, or from the router when the desk is open already
const page_of = () => location.pathname.split("/").pop();
const arriving = () => frappe.route_options?.cockpit || new URLSearchParams(location.search).get("cockpit");
const arrived = () => {
	// a list would take it for a filter
	if (frappe.route_options) delete frappe.route_options.cockpit;
	const url = new URL(location.href);
	if (!url.searchParams.has("cockpit")) return;
	url.searchParams.delete("cockpit");
	history.replaceState(history.state, "", url);
};
// one for the page: the router cannot let go of a listener
frappe.router?.on?.("change", () => window.dispatchEvent(new CustomEvent("cockpit", { detail: "routed" })));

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
		this.page = page_of();
		this.arrive();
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
		this.el.style.visibility = "";
		this.$(".wait").textContent = __("Loading dashboard…");
		this.listen();
		await this.load();
	}

	// what a message leads to goes before the reader's own choice, which stays as it is
	arrive() {
		if (page_of() !== this.page) return false; // the same dashboard on another workspace
		const to = visit(arriving(), frappe.datetime.get_today());
		if (to?.key !== this.key) return false;
		arrived();
		this.visit = to;
		return true;
	}

	// a visit ends when the reader goes elsewhere; back here, their own choice holds again
	routed() {
		if (!this.data) return;
		const here = page_of() === this.page;
		if (!here && this.visit) [this.visit, this.left] = [null, true];
		if (this.arrive() || (here && this.left)) {
			this.left = false;
			this.load();
		}
	}

	show_visit() {
		const { visit: to } = this;
		if (!to || to.shown) return;
		to.shown = true;
		const i = this.data.kpis.findIndex((k) => k.figure === to.figure);
		if (i < 0) return;
		const tile = this.$(".kp").children[i];
		tile.scrollIntoView({ block: "center" });
		tile.firstElementChild.focus({ preventScroll: true });
		if (this.data.kpis[i].why) this.why(to.figure);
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
				if (e.key === "Escape" && this.cause && e.target.closest(".why, .wy")) this.why_close();
			},
			{ signal }
		);
		this.el.addEventListener("change", (e) => e.target.dataset.keep && kept.set(e.target.dataset.keep, e.target.value), { signal });
		window.addEventListener(
			"cockpit",
			({ detail }) => {
				if (detail === "auto") this.status();
				if (detail === "routed") return this.routed();
				if (this.visit) delete this.visit[detail]; // chosen by hand now
				if (["company", "period", "compare"].includes(detail) && this.data) this.load();
			},
			{ signal }
		);
		document.addEventListener("visibilitychange", () => this.tick(), { signal });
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
			this.size.disconnect();
			return;
		}
		if (!this.at || this.busy) return;
		const left = this.every - (Date.now() - this.at);
		if (left <= 0 && !this.paused && !document.hidden && this.host.getClientRects().length) this.load();
	}

	get paused() {
		return kept.get("auto", "on") === "off";
	}

	// `fresh`: read from the database, not what was added up for somebody a moment ago
	async load(fresh = false) {
		const turn = (this.turn = (this.turn || 0) + 1);
		this.busy = true;
		this.el.classList.add("busy");
		let data;
		try {
			data = await this.ask("get", { key: this.key, ...this.chosen(), fresh });
			this.failed = false;
		} catch {
			this.failed = true;
		}
		if (turn !== this.turn) return; // another company or period was chosen meanwhile
		this.busy = false;
		this.el.classList.remove("busy");
		this.at = Date.now();
		if (this.failed) {
			if (this.data) return this.status(); // the last figures stay, with their time
			this.el.innerHTML = `<div class="wait">${esc(__("The figures could not be loaded."))} <button type="button" class="ib" data-do="refresh">${esc(__("Try again"))}</button></div>`;
			return;
		}
		if (!data) return this.host.closest(".widget")?.classList.add("hidden");
		const about = (d) => JSON.stringify([d.company, d.period]);
		const same = this.data && about(this.data) === about(data);
		if (!same) [this.values, this.changes, this.cause] = [{}, {}, null];
		this.data = data;
		this.draw(Boolean(same));
		this.show_visit();
	}

	chosen() {
		const of = (name) => this.visit?.[name] || kept.get(name, "") || null;
		return { company: of("company"), period: of("period"), compare: kept.get("compare", "") || null };
	}

	async ask(method, args) {
		// not frappe.call: a figure that fails every minute must not open a message every minute
		const response = await fetch(`/api/method/cockpit.api.${method}`, {
			method: "POST",
			headers: { "Content-Type": "application/json", Accept: "application/json", "X-Frappe-CSRF-Token": frappe.csrf_token },
			body: JSON.stringify(args),
		});
		if (!response.ok) throw new Error(response.status);
		return (await response.json()).message;
	}

	click(e) {
		const doing = e.target.closest("[data-do]");
		if (doing?.dataset.do === "refresh") return this.load(true);
		if (doing?.dataset.do === "auto") return kept.set("auto", this.paused ? "on" : "off");
		if (doing?.dataset.do === "settings") return frappe.set_route("cockpit-dashboard");
		if (doing?.dataset.do === "target") {
			const where = { key: this.key, figure: doing.dataset.figure, company: this.data.company, period: this.data.period?.choice };
			return target_form(where, month_long, () => this.load());
		}
		if (doing?.dataset.do === "alert") return alert_form({ key: this.key, figure: doing.dataset.figure, company: this.data.company }, () => this.load());
		if (doing?.dataset.do === "why") return this.cause?.figure === doing.dataset.figure ? this.why_close() : this.why(doing.dataset.figure);
		if (doing?.dataset.do === "by") return this.why(this.cause.figure, doing.dataset.by);
		if (doing?.dataset.do === "close") return this.why_close();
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
		if (!this.$(".hd")) this.shell(); // once: a new one would take the focus from the selector
		this.$(".ttl").textContent = d.title;
		this.$(".sub").textContent = d.subtitle || "";
		this.$(".link").innerHTML = d.link ? `<span ${this.to(d.link, "va")}>${esc(d.link.label)} →</span>` : "";
		this.company();
		this.period();
		this.$(".warn").hidden = !d.warning;
		this.$(".warn").textContent = d.warning || "";
		this.kpis(quiet);
		this.why_again();
		const top = [d.trend, d.donut].filter(Boolean);
		const n = d.panels.length;
		this.$(".body").innerHTML =
			(top.length ? `<div class="gr ${top.length < 2 ? "one" : ""}">${top.map((p) => this.panel(p, quiet)).join("")}</div>` : "") +
			(n ? `<div class="gr2" style="--n:${n === 4 ? 2 : Math.min(n, 3)}">${d.panels.map((p) => this.panel(p, quiet)).join("")}</div>` : "");
		this.trends.forEach((p, i) => this.plot(this.root.querySelectorAll(".ch")[i], p, !quiet));
		this.donuts();
		if (!quiet) setTimeout(() => this.root.querySelectorAll(".bf").forEach((b) => (b.style.width = `${b.dataset.w}%`)), 60);
		this.updated = clock(this.data.age);
		this.status();
	}

	shell() {
		const choices = (list) => list.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("");
		const button = (doing, title, icon) => `<button type="button" class="ib" data-do="${doing}" title="${esc(title)}" aria-label="${esc(title)}">${icon}</button>`;
		this.el.innerHTML = `
			<div class="hd"><div class="hl"><div class="ttl" role="heading" aria-level="2"></div><div class="sub"></div><div class="dates"></div><div class="link"></div></div>
				<div class="ctl"><div class="btns">
					<select class="ib pe" data-keep="period" aria-label="${esc(__("Period"))}">${choices([
			["month", __("This month")],
			["quarter", __("This quarter")],
			["year", __("This financial year")],
			["last_month", __("Last month")],
			["last_quarter", __("Last quarter")],
			["last_year", __("Last financial year")],
		])}</select>
					<select class="ib cm" data-keep="compare" aria-label="${esc(__("Compare with"))}">${choices([
			["year", __("Same days last year")],
			["before", __("The period before")],
		])}</select>
					<select class="ib co" data-keep="company" aria-label="${esc(__("Company"))}"></select></div>
					<div class="live"><span class="dot"></span><span class="st"></span>
					${button("refresh", __("Refresh now"), ICONS.refresh)}<button type="button" class="ib ap" data-do="auto"></button>
					${boot().manager ? button("settings", __("Dashboards: where and for whom"), ICONS.gear) : ""}</div></div></div>
			<div class="warn" hidden></div><div class="kp"></div><div class="why" hidden></div><div class="body"></div>`;
	}

	company() {
		const select = this.$(".co");
		const { companies, company } = this.data;
		select.innerHTML = companies.map((c) => `<option value="${esc(c.name)}">${esc(c.abbr || c.name)}</option>`).join("");
		select.value = company || "";
		select.title = company === "__all__" ? "" : company || "";
		select.hidden = companies.length < 2;
	}

	period() {
		const p = this.data.period;
		for (const [select, value] of [
			[this.$(".pe"), p?.choice],
			[this.$(".cm"), p?.compare],
		]) {
			select.hidden = !p;
			if (p) select.value = value;
		}
		const dates = p && [p.start, p.end, p.from, p.to].map((d) => `<bdi>${esc(date_long(d))}</bdi>`);
		this.$(".dates").innerHTML = p ? __("{0} to {1}, against {2} to {3}", dates) : "";
	}

	status() {
		if (!this.$(".hd")) return;
		this.el.classList.toggle("off", Boolean(this.failed));
		this.el.classList.toggle("paused", this.paused);
		this.$(".st").textContent = this.failed
			? __("No connection, figures of {0}", [this.updated])
			: this.paused
			? __("Paused, updated {0}", [this.updated])
			: __("Updated {0}", [this.updated]);
		const pause = this.$(".ap");
		pause.innerHTML = this.paused ? ICONS.resume : ICONS.pause;
		pause.title = this.paused ? __("Update by itself again") : __("Stop updating by itself");
		pause.setAttribute("aria-label", pause.title);
	}

	// the figures

	kpis(quiet) {
		const box = this.$(".kp");
		box.innerHTML = this.data.kpis
			.map((k) => {
				const spark = k.spark ? this.spark(k.spark) : "";
				const about = [k.compared ? this.compared(k) : "", k.note ? `<span>${esc(k.note)}</span>` : k.compared ? "" : this.months_change(k)].join("");
				const set = k.target ? __("Change the target of {0}", [k.label]) : __("Set a target for {0}", [k.label]);
				// beside the tile, not in it: a button within a button cannot be reached by a screen reader
				const button = k.can_target ? `<button type="button" class="tg" data-do="target" data-figure="${esc(k.figure)}" title="${esc(set)}" aria-label="${esc(set)}">${ICONS.target}</button>` : "";
				const tell = k.alert ? __("Change your alert for {0}", [k.label]) : __("Set an alert for {0}", [k.label]);
				const bell = k.figure ? `<button type="button" class="tg al ${k.alert ? "on" : ""}" data-do="alert" data-figure="${esc(k.figure)}" title="${esc(tell)}" aria-label="${esc(tell)}">${ICONS.bell}</button>` : "";
				const ask = __("Why did {0} change?", [k.label]);
				const open = this.cause?.figure === k.figure;
				const why = k.why ? `<button type="button" class="wy" data-do="why" data-figure="${esc(k.figure)}" aria-expanded="${open}" aria-label="${esc(ask)}" title="${esc(ask)}">${esc(__("Why?"))}</button>` : "";
				return `<div class="tw ${button ? "can" : ""} ${bell ? "ring" : ""} ${this.visit?.figure === k.figure && k.figure ? "hit" : ""}"><div ${this.to(k.route, "t")}>
					<div class="tl"><span class="lb">${esc(k.label)}</span><span class="bd"></span>${k.now ? `<span class="now">${esc(__("today"))}</span>` : ""}</div>
					<div class="tv" title="${esc(this.number(k.value, k.fmt, true))}">${esc(this.number(k.value, k.fmt))}</div>
					<div class="tf"><div class="ts">${about}</div>${spark}</div>${this.target(k)}</div>${button}${bell}${why}</div>`;
			})
			.join("");
		this.data.kpis.forEach((k, i) => {
			const tile = box.children[i].firstElementChild;
			const old = this.values[k.label];
			if (k.value === null || old === null) this.changes[k.label] = null;
			else if (old !== undefined && Math.abs(old - k.value) > 1e-6) {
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

	// the figure against the earlier dates
	compared(k) {
		const c = change(k.value, k.before, k.good);
		if (!c) return `<span>${esc(__("Nothing to compare"))}</span>`;
		if (c.word === "same") return `<span class="pl">${esc(__("No change"))}</span>`;
		const words = { better: __("better"), worse: __("worse"), more: __("more"), less: __("less") };
		const pct = c.pct === null ? "" : `${c.pct.toFixed(c.pct < 1 ? 1 : 0)}% `;
		const title = __("Before: {0}", [this.number(k.before, k.fmt, true)]);
		return `<span class="pl ${c.tone}" title="${esc(title)}"><i aria-hidden="true">${c.diff > 0 ? "▲" : "▼"}</i> ${pct}${esc(words[c.word])}</span><span class="df">${c.diff > 0 ? "+" : "−"}${esc(this.number(Math.abs(c.diff), k.fmt))}</span>`;
	}

	// the figure against its target: a bar, with a mark where it should be by now
	target(k) {
		const a = against(k.value, k.target);
		if (!a) return "";
		// the pace of a count falls between two whole numbers
		const left = this.number(k.fmt === "num" && a.left ? Math.max(Math.round(a.left), 1) : a.left, k.fmt);
		const words = {
			reached: __("Target reached"),
			missed: __("Missed by {0}", [left]),
			short: __("{0} short", [left]),
			over: __("{0} over the limit", [left]),
			kept: __("Limit kept"),
			below: __("{0} below the limit", [left]),
			on_pace: __("On pace"),
			ahead: __("{0} ahead of pace", [left]),
			behind: __("{0} behind pace", [left]),
		};
		const limit = !k.target.least;
		if (limit) Object.assign(words, { ahead: __("{0} above pace", [left]), behind: __("{0} below pace", [left]) });
		const of = [`${a.pct.toFixed(0)}%`, this.number(k.target.amount, k.fmt)];
		const wide = (pct) => Math.min(Math.max(pct, 0), 100).toFixed(1);
		const mark = a.mark === null ? "" : `<i style="inset-inline-start:${wide(a.mark)}%"></i>`;
		return `<div class="ta ${a.tone}" title="${esc(this.number(k.target.amount, k.fmt, true))}"><div class="tb2" aria-hidden="true"><b style="width:${wide(a.pct)}%"></b>${mark}</div>
			<div class="tx"><span>${esc(limit ? __("{0} of the limit of {1}", of) : __("{0} of {1}", of))}</span><span class="tv2">${esc(words[a.word])}</span></div></div>`;
	}

	// a figure that does not say its dates: its last whole month against the one before, without a verdict
	months_change(k) {
		if (!k.spark || !k.route) return "";
		const [before, last] = k.spark.slice(-3, -1);
		if (!(before > 0)) return "";
		const pct = ((last - before) / before) * 100;
		const months = this.months();
		return `<span>${pct >= 0 ? "▲" : "▼"} ${Math.abs(pct).toFixed(0)}% ${esc(__("{0} vs {1}", [months[1], months[0]]))}</span>`;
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

	// whole months only: the present one is not over, and would always end in a fall
	spark(months) {
		const values = months.slice(0, -1);
		const [w, h] = [72, 24];
		const max = Math.max(...values, 1);
		const min = Math.min(...values, 0);
		const points = values.map((v, i) => `${((i * w) / (values.length - 1 || 1)).toFixed(1)},${(h - 2 - ((v - min) / (max - min || 1)) * (h - 4)).toFixed(1)}`).join(" ");
		return `<svg class="sp" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true"><polyline points="${points}" fill="none" stroke="currentColor" stroke-width="1.5" vector-effect="non-scaling-stroke"/></svg>`;
	}

	// what moved a figure

	tile(figure) {
		return this.data.kpis.find((k) => k.figure === figure);
	}

	async why(figure, by) {
		// the old causes stay until the new ones are there, also through a refresh
		const old = this.cause?.figure === figure ? this.cause : null;
		const cause = (this.cause = { figure, by: by || old?.by || null, found: old?.found });
		this.why_marks();
		const box = this.$(".why");
		box.hidden = false;
		if (!cause.found) box.innerHTML = `<section class="p"><div class="em">${esc(__("Adding up…"))}</div></section>`;
		let found = null;
		try {
			const { company, period } = this.data;
			found = await this.ask("why", { key: this.key, figure, by: cause.by, company, period: period?.choice, compare: period?.compare });
		} catch {
			// said below
		}
		if (this.cause !== cause) return; // closed, or another one was asked for meanwhile
		Object.assign(cause, { found, by: found?.by || cause.by });
		this.why_draw();
		const focus = by ? box.querySelector('[aria-pressed="true"]') : box.querySelector(".pt");
		focus?.focus({ preventScroll: true });
		box.scrollIntoView({ block: "nearest" });
		// the causes are newer than the tile: bring it up to them
		const k = this.tile(figure);
		if (found && k && Math.abs(k.value - k.before - found.change) >= 0.005) this.load();
	}

	why_marks() {
		this.root.querySelectorAll(".wy").forEach((b) => b.setAttribute("aria-expanded", b.dataset.figure === this.cause?.figure));
	}

	why_close() {
		const { figure } = this.cause;
		this.cause = null;
		this.$(".why").hidden = true;
		this.why_marks();
		[...this.root.querySelectorAll(".wy")].find((b) => b.dataset.figure === figure)?.focus();
	}

	// after a refresh: the panel stays, and is worked out again only when its tile says another change
	why_again() {
		const { cause } = this;
		const k = cause && this.tile(cause.figure);
		if (!k?.why) {
			this.cause = null;
			this.$(".why").hidden = true;
			this.why_marks();
			return;
		}
		if (!cause.found) return;
		this.why_draw(); // the routes are counted anew with every drawing
		if (Math.abs(k.value - k.before - cause.found.change) < 0.005) return;
		const { company, period } = this.data;
		this.ask("why", { key: this.key, figure: cause.figure, by: cause.by, company, period: period?.choice, compare: period?.compare })
			.then((found) => {
				if (this.cause !== cause) return;
				cause.found = found;
				this.why_draw();
			})
			.catch(() => {}); // the last causes stay, as the figures do
	}

	why_draw() {
		const { found: f } = this.cause;
		const box = this.$(".why");
		// what has the focus keeps it, at the same place
		const places = ".pt, button, .wr[data-to]";
		const held = [...box.querySelectorAll(places)].indexOf(this.root.activeElement);
		const button = `<button type="button" class="ib" data-do="close" title="${esc(__("Close"))}" aria-label="${esc(__("Close"))}">✕</button>`;
		if (!f) {
			box.innerHTML = `<section class="p"><div class="ph"><span class="pt" tabindex="-1">${esc(__("The causes could not be loaded."))}</span>${button}</div></section>`;
			return;
		}
		const sign = (v) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${this.number(Math.abs(v), f.fmt)}`;
		const full = (v) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${this.number(Math.abs(v), f.fmt, true)}`;
		const amount = (v) => `<b class="df" title="${esc(full(v))}">${esc(sign(v))}</b>`;
		const member = (m) => `<div ${this.to(m.route, "wr")}><span title="${esc(m.label)}">${esc(m.label)}</span>${amount(m.value)}</div>`;
		const side = (title, list) => `<div class="wc"><div class="wh">${esc(title)}</div>${list.map(member).join("") || `<div class="wn">${esc(__("Nothing"))}</div>`}</div>`;
		// less than that is rounding
		const row = (label, v, more = "") => (Math.abs(v) >= 0.05 || more ? `<div class="wr flat ${more}"><span>${esc(label)}</span>${amount(v)}</div>` : "");
		const size = this.number(Math.abs(f.change), f.fmt);
		const title = f.change > 0 ? __("Why {0} rose by {1}", [f.label, size]) : f.change < 0 ? __("Why {0} fell by {1}", [f.label, size]) : __("{0} did not change", [f.label]);
		const tabs = f.dimensions.map((d) => `<button type="button" class="ib by" data-do="by" data-by="${esc(d.by)}" aria-pressed="${d.by === f.by}">${esc(d.label)}</button>`).join("");
		box.innerHTML = `<section class="p" aria-label="${esc(title)}"><div class="ph"><span class="pt" role="heading" aria-level="3" tabindex="-1">${esc(title)}</span><span class="wb">${tabs}${button}</span></div>
			<div class="wg">${side(__("Pushed it up"), f.up)}${side(__("Pulled it down"), f.down)}</div>
			<div class="ws">${row(__("Taxes and charges"), f.taxes)}${row(__("All others"), f.others)}${row(__("Total"), f.change, "wt")}</div>
			${f.by === "item" ? `<div class="wn">${esc(__("The amounts are those of the lines, before tax. The list shows the whole documents that contain the item."))}</div>` : ""}</section>`;
		const all = box.querySelectorAll(places);
		if (held >= 0) all[Math.min(held, all.length - 1)].focus({ preventScroll: true });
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
		let marks = "";
		p.series.forEach((s, si) => {
			const col = colour(s, si);
			if (s.bars) {
				const wide = Math.min((slot * 0.66) / bars.length, 44);
				const from = -(wide * bars.length) / 2 + bars.indexOf(s) * wide;
				s.values.forEach((v, i) => {
					if (!v) return;
					const [a, b] = [Math.min(y(v), y(0)), Math.abs(y(0) - y(v))];
					marks += `<rect ${animate ? `class="gb" style="animation-delay:${i * 25}ms"` : ""} x="${x(i) + from}" y="${a}" width="${Math.max(1, wide - 2)}" height="${b}" rx="3" fill="${col}"/>`;
				});
				return;
			}
			const at = s.values.map((v, i) => [x(i), y(v)]);
			const line = at.reduce((path, [px, py], i) => {
				if (!i) return `M${px} ${py}`;
				const [qx, qy] = at[i - 1];
				return `${path} C${(qx + px) / 2} ${qy} ${(qx + px) / 2} ${py} ${px} ${py}`;
			}, "");
			marks += `<path d="${line}" fill="none" stroke="${col}" stroke-width="2"/>`;
			marks += at.map(([px, py]) => `<circle class="pnt" cx="${px}" cy="${py}" r="${small ? 2.2 : 2.8}" stroke="${col}" stroke-width="1.6"/>`).join("");
		});
		box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(p.title)}">${grid}${marks}<line class="vl" y1="${top}" y2="${H - bottom}" opacity="0"/><rect class="ov" x="${left}" y="${top}" width="${W - left - right}" height="${H - top - bottom}" fill="transparent"/></svg><div class="tip"></div>`;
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
				const out = `<circle class="sg" data-i="${i}" cx="75" cy="75" r="58" fill="none" stroke="${colour(item, i)}" stroke-width="16" stroke-dasharray="${long} ${round - long}" stroke-dashoffset="${-gone}" transform="rotate(-90 75 75)">${grow}</circle>`;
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
				return `<div ${this.to(item.route, "bi")} title="${esc(item.label)}: ${esc(this.number(item.value, p.fmt, true))}"><div class="bl"><span><em>${i + 1}</em>${esc(item.label)}</span><b>${esc(this.number(item.value, p.fmt))}${share}</b></div><div class="bt"><div class="bf" data-w="${width}" style="width:${quiet ? width : 0}%;"></div></div></div>`;
			})
			.join("")}</div>`;
	}

	rows_head(p) {
		if (!p.items.length) return "";
		const all = p.route ? `<span ${this.to(p.route, "va")}>${esc(__("View all"))} →</span>` : "";
		return `<span class="pn"><span>${esc(__("{0} of {1}", [p.items.length, p.count.toLocaleString()]))}</span>${all}</span>`;
	}

	rows(p) {
		return `<div class="ls">${p.items
			.map((r) => {
				const value = r.value === undefined ? r.text || "" : this.number(r.value, "money", true);
				return `<div ${this.to(r.route, "lr")}><div><div class="l1">${esc(r.line1)}</div><div class="l2">${esc(r.line2)}</div></div><div class="lv">${esc(value)}${r.pill ? `<br><span class="pill">${esc(r.pill)}</span>` : ""}</div></div>`;
			})
			.join("")}</div>`;
	}

	table(p) {
		const cell = (v) => `<td>${esc(typeof v === "number" ? this.number(v, p.fmt, true) : v)}</td>`;
		return `<div class="scroll"><table><thead><tr>${p.columns.map((c) => `<th scope="col">${esc(c)}</th>`).join("")}</tr></thead><tbody>${p.items.map((r) => `<tr>${r.map(cell).join("")}</tr>`).join("")}</tbody></table></div>`;
	}
}

window.cockpit = { mount: (root, key) => new Dashboard(root, key) };
