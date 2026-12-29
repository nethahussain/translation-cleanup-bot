/**
 * പരിഭാഷ ശുദ്ധീകരണം — പരിശോധനാ സഹായി
 * Review helper for the Malayalam Wikipedia translation-cleanup project.
 *
 * Runs only on [[വിക്കിപീഡിയ:പരിഭാഷ ശുദ്ധീകരണം/പരിശോധന]]. It lists, by topic,
 * the factual problems the cleanup bot found in articles and left for editors
 * to check, each with an AI note, and lets an editor apply a prepared
 * correction or record the outcome of a check — each with one click. Every
 * edit is made with the reviewing editor's own account.
 *
 * Data lives in JSON on subpages:  …/പരിശോധന/data/index, …/data/<topic>-<n>
 * Review state is shared on:       …/പരിശോധന/status/<topic>-<n>
 *
 * Install: add to your common.js
 *   mw.loader.load('//ml.wikipedia.org/w/index.php?title=ഉപയോക്താവ്:Netha_Hussain/പരിഭാഷപരിശോധന.js&action=raw&ctype=text/javascript');
 */
(function () {
	'use strict';

	var BASE = 'വിക്കിപീഡിയ:പരിഭാഷ ശുദ്ധീകരണം/പരിശോധന';
	var cfg = window.TCR_CONFIG || {};
	var pageName = String(mw.config.get('wgPageName') || '').replace(/_/g, ' ');
	if (!cfg.force && (pageName !== BASE || mw.config.get('wgAction') !== 'view')) { return; }
	if (window.TCR_LOADED) { return; }
	window.TCR_LOADED = true;

	var M = {
		title: 'പരിഭാഷ ശുദ്ധീകരണം — പരിശോധനാ സഹായി',
		intro: 'പരിഭാഷ ശുദ്ധീകരണത്തിനിടെ ലേഖനങ്ങളിൽ കണ്ടെത്തിയ, ഉപയോക്താക്കൾ പരിശോധിക്കേണ്ട വസ്തുതാപ്രശ്നങ്ങൾ വിഷയം തിരിച്ച് ഇവിടെ കാണാം. ഒരു വിഷയം തിരഞ്ഞെടുത്ത് തുടങ്ങുക.',
		loading: 'ലോഡ് ചെയ്യുന്നു…',
		loadFail: 'വിവരങ്ങൾ ലോഡ് ചെയ്യാനായില്ല: ',
		articles: 'ലേഖനങ്ങൾ',
		issues: 'വസ്തുതാപ്രശ്നങ്ങൾ',
		part: 'ഭാഗം',
		reviewedOf: 'പരിശോധിച്ചവ: $1 / $2',
		fAll: 'എല്ലാം', fTodo: 'പരിശോധിക്കാത്തവ',
		none: 'ഈ പട്ടികയിൽ ലേഖനങ്ങളില്ല.',
		pick: 'ഇടതുവശത്തെ പട്ടികയിൽനിന്ന് ഒരു ലേഖനം തിരഞ്ഞെടുക്കുക.',
		open: 'ലേഖനം', edit: 'തിരുത്താൻ തുറക്കുക', history: 'നാൾവഴി', enSource: 'ഇംഗ്ലീഷ് ലേഖനം',
		facts: 'പരിശോധിക്കേണ്ട വസ്തുതാപ്രശ്നങ്ങൾ',
		noFacts: 'ഈ ലേഖനത്തിന് വസ്തുതാപ്രശ്നങ്ങളൊന്നും രേഖപ്പെടുത്തിയിട്ടില്ല.',
	fix: 'ഈ തിരുത്ത് വരുത്തുക', fixAll: 'എല്ലാ തിരുത്തുകളും ഒറ്റ ക്ലിക്കിൽ വരുത്തുക ($1)',
		fixNow: 'ഇപ്പോഴുള്ളത്', fixNew: 'തിരുത്തിയാൽ', aiNote: 'AI കുറിപ്പ്',
		fixSummary: 'വസ്തുതാപ്രശ്നം തിരുത്തി ($1) — പരിഭാഷാ ശുദ്ധീകരണം, [[' + BASE + '|പരിശോധനാ സഹായി]]',
		fixDone: 'തിരുത്ത് സേവ് ചെയ്തു ($1)',
		fixMissing: 'ലേഖനത്തിൽ ഈ ഭാഗം ഇപ്പോൾ കണ്ടെത്താനായില്ല (ഇതിനകം തിരുത്തിയിരിക്കാം); ലേഖനം തുറന്ന് നോക്കുക.',
		noFix: 'ഒറ്റ ക്ലിക്ക് തിരുത്ത് ഇതിന് തയ്യാറായിട്ടില്ല',
		fixAdd: 'ചേർക്കുന്നത്', fixAfter: 'ഇതിനുശേഷം',
		conf: 'AI-യുടെ ഉറപ്പ്:', cAll: 'എല്ലാം', ch: 'ഉയർന്ന ഉറപ്പ്', cm: 'ഇടത്തരം ഉറപ്പ്', cl: 'കുറഞ്ഞ ഉറപ്പ്',
		hidden: 'ഈ തിരഞ്ഞെടുപ്പിൽ പെടാത്ത $1 പ്രശ്നങ്ങൾ മറച്ചിരിക്കുന്നു.', showAll: 'എല്ലാം കാണിക്കുക',
		ready: 'ഒറ്റ ക്ലിക്ക് തിരുത്തുകൾ: $1',
		stFixed: 'തിരുത്തി', stNot: 'പ്രശ്നമല്ല', stOpen: 'തീർപ്പാക്കാത്തത്',
		by: '$1, $2',
		done: 'പരിശോധന പൂർത്തിയായി', doneNext: 'പരിശോധന പൂർത്തിയായി — അടുത്ത ലേഖനം', reopen: 'വീണ്ടും തുറക്കുക',
		reviewedBy: 'പരിശോധിച്ചത്: $1',
		saved: 'രേഖപ്പെടുത്തി', saveFail: 'രേഖപ്പെടുത്താനായില്ല: ',
		statusSummary: 'പരിശോധനാനില: [[$1]]',
		login: 'തിരുത്തുകൾ വരുത്താനും പരിശോധന രേഖപ്പെടുത്താനും ലോഗിൻ ചെയ്യണം.',
		back: '← വിഷയങ്ങൾ'
	};
	function msg(key) {
		var s = M[key], a = arguments;
		return s.replace(/\$(\d)/g, function (m, n) { return a[+n] !== undefined ? a[+n] : m; });
	}

	var api = new mw.Api();
	var user = mw.config.get('wgUserName');
	var S = { index: null, topic: null, partName: null, part: null, status: {}, wrap: null, sel: null, filter: 'todo', conf: 'all' };
	var $root;

	/* ---------- wiki access ---------- */

	function getPage(title) {
		return api.get({ action: 'query', prop: 'revisions', rvprop: 'content|ids', rvslots: 'main', titles: title, formatversion: 2 })
			.then(function (r) {
				var p = r.query.pages[0];
				if (p.missing || !p.revisions) { return { missing: true, content: '', revid: 0 }; }
				return { content: p.revisions[0].slots.main.content, revid: p.revisions[0].revid };
			});
	}
	// JSON may sit on a JSON page, or inside <pre>/<syntaxhighlight> on a wikitext page.
	function unwrap(text) {
		var m = /^\s*(<(pre|syntaxhighlight)[^>]*>)([\s\S]*)(<\/\2>)\s*$/.exec(text);
		return m ? { open: m[1], body: m[3], close: m[4] } : { open: '', body: text, close: '' };
	}
	function getJSON(title) {
		return getPage(title).then(function (p) {
			if (p.missing) { return { missing: true, data: null, revid: 0, wrap: { open: '<pre>', close: '</pre>' } }; }
			var w = unwrap(p.content);
			return { data: JSON.parse(w.body), revid: p.revid, wrap: w };
		});
	}
	function edit(params) {
		return api.postWithToken('csrf', $.extend({ action: 'edit', formatversion: 2 }, params));
	}
	function errText(code, res) {
		return (res && res.error && res.error.info) || (res && res.errors && res.errors[0] && res.errors[0].text) || String(code);
	}
	function link(title, text, query) {
		return $('<a>').attr({ href: mw.util.getUrl(title, query), target: '_blank', rel: 'noopener' }).text(text);
	}

	/* ---------- shared review state ---------- */

	function statusTitle() { return BASE + '/status/' + S.partName; }
	function loadStatus() {
		return getJSON(statusTitle()).then(function (r) { S.status = r.data || {}; S.wrap = r.wrap; });
	}
	// change(entry) mutates one article's entry; merged into the latest page text so that
	// two editors working on the same part do not overwrite each other.
	function saveStatus(title, change, tries) {
		if (!user) { mw.notify(M.login, { type: 'warn' }); return $.Deferred().reject().promise(); }
		return getJSON(statusTitle()).then(function (r) {
			var data = r.data || {};
			var e = data[title] || {};
			change(e);
			if (!e.d && !e.u && !(e.i && Object.keys(e.i).length)) { delete data[title]; } else { data[title] = e; }
			var p = { title: statusTitle(), text: r.wrap.open + JSON.stringify(data) + r.wrap.close, summary: msg('statusSummary', title) };
			if (r.missing) { p.createonly = 1; } else { p.baserevid = r.revid; }
			return edit(p).then(function () { S.status = data; }, function (code, res) {
				if ((code === 'editconflict' || code === 'articleexists') && (tries || 0) < 3) {
					return saveStatus(title, change, (tries || 0) + 1);
				}
				mw.notify(M.saveFail + errText(code, res), { type: 'error' });
				return $.Deferred().reject(code);
			});
		});
	}
	function stamp() { return [user, new Date().toISOString().slice(0, 10)]; }
	function entry(a) { return S.status[a.t] || {}; }
	function issueState(a, i) { var e = entry(a); return e.i && e.i[i] ? e.i[i] : null; }
	function isDone(a) { return !!entry(a).d; }

	/* ---------- rendering ---------- */

	function css() {
		mw.util.addCSS([
			'#tcr{--b:var(--border-color-base,#a2a9b1);--sub:var(--background-color-interactive-subtle,#f8f9fa);--pro:var(--color-progressive,#36c);--mut:var(--color-subtle,#54595d);font-size:.95em;line-height:1.55}',
			'#tcr h2{margin:.2em 0 .4em;border:0;font-size:1.35em}',
			'#tcr .tcr-topics{display:grid;grid-template-columns:repeat(auto-fill,minmax(15em,1fr));gap:.6em;margin:.8em 0}',
			'#tcr .tcr-topic{border:1px solid var(--b);border-radius:4px;padding:.6em .8em;background:var(--sub);cursor:pointer;text-align:start;font:inherit;color:inherit}',
			'#tcr .tcr-topic:hover,#tcr .tcr-topic:focus{border-color:var(--pro);outline:0}',
			'#tcr .tcr-topic b{display:block;font-size:1.05em}',
			'#tcr .tcr-mut{color:var(--mut);font-size:.9em}',
			'#tcr .tcr-bar{display:flex;flex-wrap:wrap;gap:.5em;align-items:center;margin:.4em 0 .7em}',
			'#tcr .tcr-cols{display:flex;gap:1em;align-items:flex-start}',
			'#tcr .tcr-list{flex:0 0 19em;max-height:80vh;overflow:auto;border:1px solid var(--b);border-radius:4px;margin:0;padding:0;list-style:none}',
			'#tcr .tcr-list li{padding:.4em .6em;border-bottom:1px solid var(--b);cursor:pointer;display:flex;gap:.4em;justify-content:space-between}',
			'#tcr .tcr-list li:last-child{border-bottom:0}',
			'#tcr .tcr-list li:hover{background:var(--sub)}',
			'#tcr .tcr-list li.tcr-on{background:var(--background-color-progressive-subtle,#eaf3ff);box-shadow:inset 3px 0 0 var(--pro)}',
			'#tcr .tcr-list li.tcr-done .tcr-t{color:var(--mut)}',
			'#tcr .tcr-badge{flex:none;font-size:.8em;border-radius:1em;padding:0 .55em;background:var(--sub);border:1px solid var(--b);white-space:nowrap;align-self:center}',
			'#tcr .tcr-badge.tcr-ok{background:#d5fdf4;border-color:#14866d;color:#096450}',
			'#tcr .tcr-main{flex:1;min-width:0}',
			'#tcr .tcr-card{border:1px solid var(--b);border-radius:4px;padding:.7em .9em;margin-bottom:.8em}',
			'#tcr .tcr-card h3{margin:0 0 .4em;padding:0;font-size:1.05em}',
			'#tcr .tcr-art{font-size:1.3em;font-weight:bold;margin:0 0 .15em}',
			'#tcr .tcr-links a{margin-inline-end:.9em}',
			'#tcr button.tcr-btn{font:inherit;border:1px solid var(--b);background:var(--sub);color:inherit;border-radius:3px;padding:.25em .7em;cursor:pointer}',
			'#tcr button.tcr-btn:hover{border-color:var(--pro)}',
			'#tcr button.tcr-btn[disabled]{opacity:.55;cursor:default}',
			'#tcr button.tcr-pri{background:var(--pro);border-color:var(--pro);color:#fff;font-weight:bold}',
			'#tcr button.tcr-bad{color:var(--color-destructive,#d73333)}',
			'#tcr button.tcr-sel{background:#d5fdf4;border-color:#14866d;color:#096450;font-weight:bold}',
			'#tcr .tcr-issue{border-top:1px solid var(--b);padding:.6em 0}',
			'#tcr .tcr-issue:first-of-type{border-top:0}',
			'#tcr .tcr-issue.tcr-closed .tcr-text{color:var(--mut)}',
			'#tcr .tcr-acts{display:flex;flex-wrap:wrap;gap:.4em;align-items:center;margin-top:.4em}',
			'#tcr .tcr-fix{margin:.45em 0 0;padding:.5em .7em;background:var(--sub);border-radius:3px}',
			'#tcr .tcr-fix dl{margin:0;display:grid;grid-template-columns:max-content 1fr;gap:.2em .7em}',
			'#tcr .tcr-fix dt{font-weight:normal;color:var(--mut);margin:0}',
			'#tcr .tcr-fix dd{margin:0}',
			'#tcr .tcr-fix del{background:#ffe9e5;text-decoration:line-through;color:#8f3c35}',
			'#tcr .tcr-fix ins{background:#d5fdf4;text-decoration:none;color:#096450}',
			'#tcr .tcr-note{margin-top:.4em;font-style:italic}',
			'#tcr .tcr-ctx{color:var(--mut)}',
			'#tcr .tcr-c{font-size:.8em;border-radius:1em;padding:0 .6em;border:1px solid;white-space:nowrap;align-self:flex-start;flex:none}',
			'#tcr .tcr-c-h{background:#d5fdf4;border-color:#14866d;color:#096450}',
			'#tcr .tcr-c-m{background:#fef6e7;border-color:#ab7f2a;color:#6e5310}',
			'#tcr .tcr-c-l{background:#ffe9e5;border-color:#b32424;color:#8f3c35}',
			'#tcr .tcr-sep{width:1px;align-self:stretch;background:var(--b);margin:0 .2em}',
			'#tcr .tcr-foot{display:flex;flex-wrap:wrap;gap:.6em;align-items:center}',
			'@media(max-width:800px){#tcr .tcr-cols{display:block}#tcr .tcr-list{max-height:16em;margin-bottom:.8em}}'
		].join('\n'));
	}

	function btn(label, cls, fn) {
		return $('<button>').attr('type', 'button').addClass('tcr-btn ' + (cls || '')).text(label).on('click', fn);
	}
	// Runs an action that returns a promise; disables the button meanwhile.
	function busy($b, fn) {
		return function () {
			if ($b.prop('disabled')) { return; }
			$b.prop('disabled', true);
			$.when(fn()).always(function () { $b.prop('disabled', false); });
		};
	}

	function showTopics() {
		S.topic = S.part = S.sel = null;
		setHash();
		var $g = $('<div>').addClass('tcr-topics');
		S.index.topics.forEach(function (t) {
			$('<button>').attr('type', 'button').addClass('tcr-topic')
				.append($('<b>').text(t.label))
				.append($('<span>').addClass('tcr-mut').text(t.articles + ' ' + M.articles + ' · ' + t.issues + ' ' + M.issues))
				.append(t.fx ? $('<span>').addClass('tcr-mut').css('display', 'block').text(msg('ready', t.fx.h + t.fx.m + t.fx.l)) : null)
				.on('click', function () { openTopic(t.key, 0); })
				.appendTo($g);
		});
		$root.empty().append($('<h2>').text(M.title), $('<p>').text(M.intro));
		if (!user) { $root.append($('<p>').addClass('tcr-mut').text(M.login)); }
		$root.append($g);
	}

	function openTopic(key, partIdx, selTitle) {
		var t = S.index.topics.filter(function (x) { return x.key === key; })[0];
		if (!t) { return showTopics(); }
		partIdx = Math.max(0, Math.min(partIdx || 0, t.parts.length - 1));
		S.topic = t; S.partIdx = partIdx; S.partName = t.parts[partIdx].name; S.sel = null;
		$root.empty().append($('<p>').text(M.loading));
		return $.when(getJSON(BASE + '/data/' + S.partName), loadStatus()).then(function (r) {
			S.part = r.data;
			var a = selTitle && S.part.articles.filter(function (x) { return x.t === selTitle; })[0];
			if (a) { S.filter = 'all'; }
			S.sel = a || null;
			showPart();
		}, fail);
	}

	// Open (not yet settled) prepared corrections of an article, optionally of one confidence.
	function openFixes(a, conf) {
		return (a.x || []).filter(function (x) {
			return x.find && !issueState(a, x.i) && (!conf || conf === 'all' || x.c === conf);
		});
	}
	function visible() {
		return S.part.articles.filter(function (a) {
			if (S.conf !== 'all' && a !== S.sel && !openFixes(a, S.conf).length) { return false; }
			if (S.filter === 'todo') { return !isDone(a) || a === S.sel; }
			return true;
		});
	}

	function showPart() {
		var t = S.topic, arts = S.part.articles;
		var nDone = arts.filter(isDone).length;
		var $bar = $('<div>').addClass('tcr-bar').append(btn(M.back, '', showTopics));
		if (t.parts.length > 1) {
			var $sel = $('<select>').on('change', function () { openTopic(t.key, +this.value); });
			t.parts.forEach(function (p, i) {
				$('<option>').val(i).text(M.part + ' ' + (i + 1) + ' / ' + t.parts.length).prop('selected', i === S.partIdx).appendTo($sel);
			});
			$bar.append($sel);
		}
		[['todo', M.fTodo], ['all', M.fAll]].forEach(function (f) {
			$bar.append(btn(f[1], S.filter === f[0] ? 'tcr-sel' : '', function () { S.filter = f[0]; showPart(); }));
		});
		if (arts.some(function (a) { return a.x && a.x.length; })) {
			$bar.append($('<span>').addClass('tcr-sep'), $('<span>').addClass('tcr-mut').text(M.conf));
			[['all', M.cAll], ['h', M.ch], ['m', M.cm], ['l', M.cl]].forEach(function (f) {
				$bar.append(btn(f[1], S.conf === f[0] ? 'tcr-sel' : '', function () { S.conf = f[0]; showPart(); }));
			});
		}
		$bar.append($('<span>').addClass('tcr-sep'), $('<span>').addClass('tcr-mut').text(msg('reviewedOf', nDone, arts.length)));

		var $list = $('<ul>').addClass('tcr-list');
		var vis = visible();
		vis.forEach(function (a) {
			var $li = $('<li>').toggleClass('tcr-on', a === S.sel).toggleClass('tcr-done', isDone(a))
				.append($('<span>').addClass('tcr-t').text(a.t))
				.on('click', function () { S.sel = a; showPart(); });
			if (isDone(a)) {
				$li.append($('<span>').addClass('tcr-badge tcr-ok').text('✓'));
			} else if (S.conf !== 'all') {
				$li.append($('<span>').addClass('tcr-c tcr-c-' + S.conf).text(openFixes(a, S.conf).length));
			} else if (a.f.length) {
				$li.append($('<span>').addClass('tcr-badge').text(a.f.length));
			}
			$list.append($li);
		});
		if (!vis.length) { $list.append($('<li>').text(M.none)); }

		var $main = $('<div>').addClass('tcr-main');
		if (S.sel) { renderArticle($main, S.sel); } else { $main.append($('<p>').addClass('tcr-mut').text(M.pick)); }
		$root.empty().append($('<h2>').text(t.label), $bar, $('<div>').addClass('tcr-cols').append($list, $main));
		var on = $list.find('.tcr-on')[0];
		if (on && on.scrollIntoView) { on.scrollIntoView({ block: 'nearest' }); }
		setHash();
	}

	function renderArticle($m, a) {
		var e = entry(a);
		var $head = $('<div>').addClass('tcr-card');
		$head.append($('<p>').addClass('tcr-art').text(a.t));
		var $links = $('<p>').addClass('tcr-links').append(link(a.t, M.open), link(a.t, M.edit, { action: 'edit' }), link(a.t, M.history, { action: 'history' }));
		if (a.en) {
			$links.append($('<a>').attr({ href: 'https://en.wikipedia.org/wiki/' + encodeURIComponent(a.en.replace(/ /g, '_')), target: '_blank', rel: 'noopener' }).text(M.enSource + ': ' + a.en));
		}
		$head.append($links);
		$m.append($head);

		$m.append(factsCard(a));

		var $foot = $('<div>').addClass('tcr-foot');
		if (e.d) {
			$foot.append($('<span>').addClass('tcr-badge tcr-ok').text('✓ ' + msg('reviewedBy', msg('by', e.d[0], e.d[1]))));
			var $r = btn(M.reopen, '');
			$r.off('click').on('click', busy($r, function () {
				return saveStatus(a.t, function (x) { delete x.d; }).then(showPart);
			}));
			$foot.append($r);
		} else {
			var $d = btn(M.doneNext, 'tcr-pri');
			$d.off('click').on('click', busy($d, function () {
				var vis = visible(), next = vis[vis.indexOf(a) + 1] || null;
				return saveStatus(a.t, function (x) { x.d = stamp(); }).then(function () {
					mw.notify(M.saved); S.sel = next; showPart();
				});
			}));
			$foot.append($d);
		}
		$m.append($foot);
	}

	// Trim the unchanged start and end (on word boundaries) so the editor sees what changes.
	function split(a, b) {
		var p = 0, n = Math.min(a.length, b.length);
		while (p < n && a.charAt(p) === b.charAt(p)) { p++; }
		var q = 0;
		while (q < n - p && a.charAt(a.length - 1 - q) === b.charAt(b.length - 1 - q)) { q++; }
		while (p > 0 && p < a.length && !/\s/.test(a.charAt(p - 1))) { p--; }
		while (q > 0 && !/\s/.test(a.charAt(a.length - q))) { q--; }
		return { pre: a.slice(0, p), del: a.slice(p, a.length - q), ins: b.slice(p, b.length - q), post: a.slice(a.length - q) };
	}

	function fixesFor(a) {
		var by = {};
		(a.x || []).forEach(function (x) { by[x.i] = x; });
		return by;
	}

	// Applies prepared corrections (find -> replace) to the live article in one edit.
	function applyFixes(a, list) {
		return getPage(a.t).then(function (cur) {
			var text = cur.content, ok = [];
			list.forEach(function (x) {
				if (x.find && text.split(x.find).length === 2) {
					text = text.replace(x.find, function () { return x.replace; });
					ok.push(x);
				}
			});
			if (!ok.length) { mw.notify(M.fixMissing, { type: 'warn' }); return; }
			return edit({ title: a.t, text: text, baserevid: cur.revid, nocreate: 1, summary: msg('fixSummary', ok.length) }).then(function () {
				return saveStatus(a.t, function (e) {
					e.i = e.i || {};
					ok.forEach(function (x) { e.i[x.i] = ['f'].concat(stamp()); });
				});
			}).then(function () {
				mw.notify(msg('fixDone', ok.length) + (ok.length < list.length ? ' — ' + M.fixMissing : ''));
				showPart();
			}, function (code, res) {
				if (code) { mw.notify(M.saveFail + errText(code, res), { type: 'error' }); }
			});
		});
	}

	function factsCard(a) {
		var $c = $('<div>').addClass('tcr-card').append($('<h3>').text(M.facts + (a.f.length ? ' (' + a.f.length + ')' : '')));
		if (!a.f.length) { return $c.append($('<p>').addClass('tcr-mut').text(M.noFacts)); }
		var fx = fixesFor(a);
		var open = openFixes(a, S.conf), hidden = 0;
		if (user && open.length > 1) {
			var $all = btn(msg('fixAll', open.length), 'tcr-pri');
			$all.off('click').on('click', busy($all, function () { return applyFixes(a, open); }));
			$c.append($('<div>').addClass('tcr-acts').append($all));
		}
		a.f.forEach(function (text, i) {
			var st = issueState(a, i), x = fx[i];
			if (S.conf !== 'all' && !(x && x.find && x.c === S.conf)) { hidden++; return; }
			var $i = $('<div>').addClass('tcr-issue').toggleClass('tcr-closed', !!st);
			$i.append($('<div>').addClass('tcr-text').text((i + 1) + '. ' + text));
			if (x) {
				var $f = $('<div>').addClass('tcr-fix');
				if (x.find) {
					var d = split(x.find, x.replace);
					if (!d.del) {                      // pure addition after an existing passage
						$f.append($('<dl>').append(
							$('<dt>').text(M.fixAfter), $('<dd>').addClass('tcr-ctx').text(d.pre),
							$('<dt>').text(M.fixAdd), $('<dd>').append($('<ins>').text(d.ins), $('<span>').addClass('tcr-ctx').text(d.post))));
					} else {
						$f.append($('<dl>').append(
							$('<dt>').text(M.fixNow), $('<dd>').append($('<span>').addClass('tcr-ctx').text(d.pre), $('<del>').text(d.del), $('<span>').addClass('tcr-ctx').text(d.post)),
							$('<dt>').text(M.fixNew), $('<dd>').append($('<span>').addClass('tcr-ctx').text(d.pre), $('<ins>').text(d.ins), $('<span>').addClass('tcr-ctx').text(d.post))));
					}
				}
				if (x.note) { $f.append($('<div>').addClass('tcr-note').text(M.aiNote + ': ' + x.note)); }
				$i.append($f);
			}
			var $acts = $('<div>').addClass('tcr-acts');
			if (x && x.find && x.c) { $acts.append($('<span>').addClass('tcr-c tcr-c-' + x.c).text(M['c' + x.c])); }
			if (st) {
				$acts.append($('<span>').addClass('tcr-badge tcr-ok').text((st[0] === 'f' ? M.stFixed : M.stNot) + ' — ' + msg('by', st[1], st[2])));
			}
			if (user) {
				if (!st && x && x.find) {
					var $x = btn(M.fix, 'tcr-pri');
					$x.off('click').on('click', busy($x, function () { return applyFixes(a, [x]); }));
					$acts.append($x);
				} else if (!st) {
					$acts.append($('<span>').addClass('tcr-mut').text(M.noFix));
				}
				[['f', M.stFixed], ['n', M.stNot]].forEach(function (o) {
					var $b = btn(o[1], st && st[0] === o[0] ? 'tcr-sel' : '');
					$b.off('click').on('click', busy($b, function () {
						return saveStatus(a.t, function (e) {
							e.i = e.i || {};
							if (e.i[i] && e.i[i][0] === o[0]) { delete e.i[i]; } else { e.i[i] = [o[0]].concat(stamp()); }
						}).then(showPart);
					}));
					$acts.append($b);
				});
			}
			$c.append($i.append($acts));
		});
		if (hidden) {
			$c.append($('<p>').addClass('tcr-mut').text(msg('hidden', hidden) + ' ')
				.append($('<a>').attr('href', '#').text(M.showAll).on('click', function (ev) { ev.preventDefault(); S.conf = 'all'; showPart(); })));
		}
		return $c;
	}

	/* ---------- start ---------- */

	function setHash() {
		var h = S.topic ? '#tcr/' + S.topic.key + '/' + (S.partIdx + 1) + (S.sel ? '/' + encodeURIComponent(S.sel.t) : '') : '#tcr';
		if (location.hash !== h && window.history && history.replaceState) { history.replaceState(null, '', h); }
	}
	function fail(code, res) {
		$root.empty().append($('<p>').addClass('error').text(M.loadFail + errText(code, res)));
	}
	function start() {
		css();
		$root = $('<div>').attr({ id: 'tcr', lang: 'ml' }).text(M.loading);
		var $host = $('#tcr-host');
		if ($host.length) { $host.empty().append($root); } else { $('#mw-content-text').prepend($root); }
		getJSON(BASE + '/data/index').then(function (r) {
			if (r.missing) { return fail('missing'); }
			S.index = r.data;
			var m = /^#tcr\/([a-z]+)\/(\d+)(?:\/(.+))?$/.exec(location.hash);
			if (m) { openTopic(m[1], +m[2] - 1, m[3] && decodeURIComponent(m[3])); } else { showTopics(); }
		}, fail);
	}
	mw.loader.using(['mediawiki.api', 'mediawiki.util']).then(function () { $(start); });
}());
