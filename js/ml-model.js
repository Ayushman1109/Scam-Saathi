/*  ml-model.js — small on-device scam classifier (no network, no dependencies).
 *
 *  Model: logistic regression over character n-grams and word n-grams.
 *  The weights are trained offline by ml/train.py and stored in js/ml-weights.js.
 *  This file is the ONLY place features are computed: the trainer calls featurize()
 *  through ml/featurize.js, so training and the browser always see identical features.
 *
 *    ScamML.predict("aapka SIM block ho jayega ...")
 *      -> { probability: 0.97, topWords: ["block", "sim", ...] }
 */
(function (root) {
  "use strict";

  var SHORTENERS = ["bit.ly", "tinyurl.com", "is.gd", "cutt.ly", "rb.gy", "t.ly", "shorturl.at", "goo.gl", "ow.ly", "t.me", "wa.me", "tiny.cc"];
  var URL_RE = /(?:https?:\/\/|www\.)[^\s]+|\b[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.(?:com|in|net|org|co|xyz|top|online|site|info|live|click|buzz|shop|ly|gl|me|io|app|link|gov|nic|ac)(?:\.[a-z]{2,3})?(?:\/[^\s]*)?/gi;
  var LEET = { "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "@": "a", "$": "s" };

  // ---------- normalisation ----------
  function normalize(s) {
    s = String(s || "").normalize("NFC").toLowerCase();
    s = s.replace(/[\u200B-\u200D\uFEFF]/g, "");                 // zero-width characters
    s = s.replace(/\u093C/g, "").replace(/\u0901/g, "\u0902");    // nukta; chandrabindu -> anusvara
    s = s.replace(/[\u0966-\u096F]/g, function (d) { return String(d.charCodeAt(0) - 0x0966); });
    s = s.replace(/[\u09E6-\u09EF]/g, function (d) { return String(d.charCodeAt(0) - 0x09E6); });
    // links: keep the host words (they carry signal), drop the path
    s = s.replace(URL_RE, function (u) {
      var host = u.replace(/^https?:\/\//, "").replace(/^www\./, "").split(/[\/?#]/)[0];
      var isShort = SHORTENERS.some(function (d) { return host === d; });
      return " zurl " + (isShort ? "zshort " : "") + host.replace(/[.\-_]/g, " ") + " ";
    });
    s = s.replace(/₹/g, " rs ");
    s = s.replace(/(\d),(?=\d)/g, "$1");                          // 10,000 -> 10000
    // leetspeak: digits/symbols sitting between letters ("upd@te", "veri5y") -> letters
    s = s.replace(/[a-z][a-z0-9@$]*[0-9@$][a-z0-9@$]*[a-z]/g, function (w) {
      var letters = w.replace(/[^a-z]/g, "").length;
      if (letters < 2 * (w.length - letters)) return w;            // mostly digits: leave it
      return w.replace(/[0-9@$]/g, function (c) { return LEET[c] || c; });
    });
    s = s.replace(/([a-z\u0900-\u097F\u0980-\u09FF])\1{2,}/g, "$1$1"); // bhejooo -> bhejoo
    // numbers -> shape tokens, so the model learns "10-digit phone" / "amount" not exact values
    s = s.replace(/(?:\+?91[\s-]?)?\b[6-9]\d{4}\s?\d{5}\b/g, " zphone ");
    s = s.replace(/\d+/g, function (d) { return d.length <= 3 ? " znum " : (d.length <= 6 ? " zmid " : " zlong "); });
    return s;
  }

  function tokenize(s) {
    return normalize(s).split(/[^\p{L}\p{M}\p{N}]+/u).filter(Boolean);
  }

  // Features: word unigrams (w:), word bigrams (b:), character 3-5 grams inside each word (c:)
  // Returns the list of distinct features, plus which word index produced each (for explanations).
  function featurize(text) {
    var toks = tokenize(text);
    var seen = Object.create(null), feats = [], owner = [];
    function add(f, i) { if (!seen[f]) { seen[f] = 1; feats.push(f); owner.push(i); } }
    for (var i = 0; i < toks.length; i++) {
      var t = toks[i];
      add("w:" + t, i);
      if (i + 1 < toks.length) add("b:" + t + "_" + toks[i + 1], i);
      if (t.charAt(0) === "z" && /^z(url|short|phone|num|mid|long)$/.test(t)) continue;
      var chars = Array.from("<" + t + ">");
      for (var n = 3; n <= 5; n++) {
        for (var k = 0; k + n <= chars.length; k++) add("c:" + chars.slice(k, k + n).join(""), i);
      }
    }
    return { tokens: toks, features: feats, owner: owner };
  }

  var MODEL = null;
  function load(m) { MODEL = m; }
  function loaded() { return !!MODEL; }

  function predict(text) {
    if (!MODEL) return null;
    var fz = featurize(text), W = MODEL.weights;
    var hit = [], sum = 0;
    for (var i = 0; i < fz.features.length; i++) {
      var w = W[fz.features[i]];
      if (w !== undefined) { hit.push(i); sum += w; }
    }
    var norm = hit.length ? Math.sqrt(hit.length) : 1;
    var z = MODEL.bias + sum / norm;
    var p = 1 / (1 + Math.exp(-z));

    // explanation: how much each word of the message pushed the score towards "scam"
    var perWord = {};
    hit.forEach(function (i) {
      var word = fz.tokens[fz.owner[i]];
      perWord[word] = (perWord[word] || 0) + W[fz.features[i]] / norm;
    });
    var topWords = Object.keys(perWord)
      .filter(function (w) { return perWord[w] > 0.15 && !/^z(num|mid|long)$/.test(w); })
      .sort(function (a, b) { return perWord[b] - perWord[a]; })
      .slice(0, 5)
      .map(function (w) {
        return { zurl: "web link", zshort: "short link", zphone: "phone number" }[w] || w;
      });
    return { probability: p, logit: z, topWords: topWords, known: hit.length };
  }

  var api = { normalize: normalize, tokenize: tokenize, featurize: featurize, load: load, loaded: loaded, predict: predict };

  if (typeof module !== "undefined" && module.exports) {
    try { load(require("./ml-weights.js")); } catch (e) { /* not trained yet */ }
    module.exports = api;
  } else {
    if (root.SCAM_ML_WEIGHTS) load(root.SCAM_ML_WEIGHTS);
    root.ScamML = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
