// IronHamlet marketing site: navigation, restrained reveal, integration points, and the inquiry form.
// No third-party scripts. The form endpoint is public by design (it identifies
// a form, not an account) and carries no credentials.
(function () {
  "use strict";

  // Navigation: a mobile menu button and disclosure sub-menus. Escape closes the innermost open menu and returns
  // focus to its button; a click outside closes sub-menus. Without JavaScript every destination is still linked
  // from the section index pages and the footer.
  var toggle = document.querySelector(".nav-toggle");
  var nav = document.getElementById("site-nav");
  var subs = Array.prototype.slice.call(document.querySelectorAll(".nav-sub-toggle"));
  function setSub(btn, open) {
    var menu = document.getElementById(btn.getAttribute("aria-controls"));
    btn.setAttribute("aria-expanded", open ? "true" : "false");
    if (menu) menu.classList.toggle("open", open);
  }
  function setNav(open) {
    if (!toggle || !nav) return;
    nav.classList.toggle("open", open);
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
    if (!open) subs.forEach(function (b) { setSub(b, false); });
  }
  if (toggle && nav) {
    toggle.addEventListener("click", function () { setNav(!nav.classList.contains("open")); });
  }
  subs.forEach(function (btn) {
    btn.addEventListener("click", function (ev) {
      ev.stopPropagation();
      var open = btn.getAttribute("aria-expanded") !== "true";
      subs.forEach(function (b) { if (b !== btn) setSub(b, false); });
      setSub(btn, open);
    });
  });
  document.addEventListener("click", function (ev) {
    subs.forEach(function (b) { if (!b.parentNode.contains(ev.target)) setSub(b, false); });
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key !== "Escape") return;
    var openSub = subs.filter(function (b) { return b.getAttribute("aria-expanded") === "true"; })[0];
    if (openSub) { setSub(openSub, false); openSub.focus(); return; }
    if (nav && nav.classList.contains("open")) { setNav(false); toggle.focus(); }
  });
  if (window.matchMedia) {
    var wide = window.matchMedia("(min-width: 1081px)");
    var onWide = function () { if (wide.matches) setNav(false); };
    if (wide.addEventListener) wide.addEventListener("change", onWide);
  }

  var year = document.getElementById("year");
  if (year) year.textContent = String(new Date().getFullYear());

  // Reveal: only elements below the fold at load are hidden, so nothing flashes.
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var items = document.querySelectorAll(".reveal");
  if (!reduce && "IntersectionObserver" in window && items.length) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { e.target.classList.remove("pending"); io.unobserve(e.target); }
      });
    }, { rootMargin: "0px 0px -8% 0px" });
    Array.prototype.forEach.call(items, function (el) {
      if (el.getBoundingClientRect().top > window.innerHeight) { el.classList.add("pending"); io.observe(el); }
    });
  }

  // Integration points (inert until configured). Purchasing and sign-in stay
  // disabled while their data-* endpoint attribute is empty; no request is made.
  //   [data-checkout-endpoint]  Stripe Checkout session creator (POST {product}) -> {url}
  //   [data-app-url]            customer application sign-in URL
  Array.prototype.forEach.call(document.querySelectorAll("[data-checkout-endpoint]"), function (btn) {
    var endpoint = btn.getAttribute("data-checkout-endpoint");
    if (!endpoint) return;
    btn.removeAttribute("disabled");
    btn.removeAttribute("aria-disabled");
    btn.addEventListener("click", function () {
      btn.setAttribute("aria-busy", "true");
      fetch(endpoint, { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ product: btn.getAttribute("data-product") }) })
        .then(function (r) { return r.ok ? r.json() : Promise.reject(r); })
        .then(function (b) { if (b && typeof b.url === "string" && /^https:\/\/checkout\.stripe\.com\//.test(b.url)) window.location.href = b.url; else throw new Error("bad"); })
        .catch(function () { btn.removeAttribute("aria-busy"); var m = document.getElementById("checkout-status"); if (m) m.textContent = "Checkout is unavailable right now. Please try again shortly or contact us."; });
    });
  });
  Array.prototype.forEach.call(document.querySelectorAll("[data-app-url]"), function (a) {
    var url = a.getAttribute("data-app-url");
    if (!url || !/^https:\/\//.test(url)) return;
    a.setAttribute("href", url);
    a.removeAttribute("aria-disabled");
    a.classList.remove("is-disabled");
  });

  // Lead form. When data-endpoint is set, the request is POSTed to the hosted
  // form backend and success is shown only when that backend confirms it
  // accepted the submission. When data-endpoint is empty, the form opens a
  // pre-filled email to data-mailto instead. The backend is Formspree; its form
  // URL is public by design. No credentials live in this file.
  var form = document.getElementById("lead-form");
  if (!form) return;

  // Pre-select the subject from the link that brought the visitor here (/contact/?interest=demo). Only known
  // keys are accepted; anything else leaves the form untouched. Nothing is submitted automatically.
  var INTEREST = { demo: "Demonstration", pilot: "Pilot", partner: "Partnership", "early-access": "Early access",
    enterprise: "Enterprise licensing", consultancy: "Consultancy licensing", research: "Research collaboration",
    training: "Training provider", individual: "Individual access", support: "Support" };
  try {
    var key = new URLSearchParams(window.location.search).get("interest");
    var sel = form.elements.interest;
    if (key && Object.prototype.hasOwnProperty.call(INTEREST, key) && sel) {
      Array.prototype.forEach.call(sel.options, function (o) { if (o.value === INTEREST[key]) sel.value = o.value; });
    }
  } catch (e) { /* older browsers: no pre-selection */ }

  var status = document.getElementById("form-status");
  var submit = form.querySelector("button[type=submit]");
  var started = Date.now();
  var MIN_FILL_MS = 3000;
  var TIMEOUT_MS = 15000;
  var EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

  function setStatus(kind, text, mailtoHref) {
    status.className = "form-status" + (kind ? " " + kind : "");
    status.textContent = text;
    if (mailtoHref) {
      status.appendChild(document.createTextNode(" "));
      var a = document.createElement("a");
      a.href = mailtoHref;
      a.textContent = "Email your request to " + form.getAttribute("data-mailto") + " instead.";
      status.appendChild(a);
    }
  }

  function fieldError(input, msg) {
    var err = document.getElementById(input.id + "-err");
    if (msg) {
      input.setAttribute("aria-invalid", "true");
      if (err) { err.textContent = msg; err.hidden = false; }
    } else {
      input.removeAttribute("aria-invalid");
      if (err) { err.textContent = ""; err.hidden = true; }
    }
  }

  function validate() {
    var checks = [
      [form.elements.name, function (v) { return v.trim().length >= 2 ? "" : "Enter your full name."; }],
      [form.elements.email, function (v) {
        if (!v.trim()) return "Enter your business email address.";
        return EMAIL_RE.test(v.trim()) ? "" : "Enter a valid email address, for example name@company.com.";
      }],
      [form.elements.interest, function (v) { return v ? "" : "Choose what you are interested in."; }],
      [form.elements.consent, function () { return form.elements.consent.checked ? "" : "Please confirm we may use these details to respond to you."; }]
    ];
    var first = null;
    checks.forEach(function (c) {
      var msg = c[1](c[0].value || "");
      fieldError(c[0], msg);
      if (msg && !first) first = c[0];
    });
    return first;
  }

  function subjectFor(data) {
    var who = (data.get("organization") || data.get("name") || "").trim();
    return "IronHamlet " + (data.get("interest") || "") + " inquiry" + (who ? " - " + who : "");
  }

  function mailtoHref(data) {
    var lines = [
      "Name: " + (data.get("name") || ""),
      "Email: " + (data.get("email") || ""),
      "Company / organization: " + (data.get("organization") || ""),
      "Interest: " + (data.get("interest") || ""),
      "Team size: " + (data.get("team_size") || ""),
      "Preferred contact method: " + (data.get("contact_method") || ""),
      "",
      data.get("message") || ""
    ];
    return "mailto:" + form.getAttribute("data-mailto") + "?subject=" + encodeURIComponent(subjectFor(data)) +
      "&body=" + encodeURIComponent(lines.join("\n"));
  }

  ["name", "email", "interest", "consent"].forEach(function (n) {
    var el = form.elements[n];
    el.addEventListener(el.type === "checkbox" || el.tagName === "SELECT" ? "change" : "blur", function () {
      if (el.getAttribute("aria-invalid") === "true") validate();
    });
  });

  var busy = false;
  form.addEventListener("submit", function (ev) {
    ev.preventDefault();
    if (busy) return;
    var invalid = validate();
    if (invalid) {
      setStatus("err", "Please correct the highlighted fields.");
      invalid.focus();
      return;
    }

    var data = new FormData(form);
    // Honeypot: only automated clients fill the hidden field. Discard silently.
    if (data.get("_gotcha")) {
      form.reset();
      setStatus("ok", "Thank you. Your request has been sent.");
      return;
    }
    if (Date.now() - started < MIN_FILL_MS) {
      setStatus("err", "That was very fast. Please review your details and press Send request again.");
      started = 0;
      return;
    }

    var endpoint = form.getAttribute("data-endpoint");
    if (!endpoint) {
      window.location.href = mailtoHref(data);
      setStatus("ok", "Your email application should open with the request filled in. Your request is sent once you send that email.");
      return;
    }

    data.set("_subject", subjectFor(data));
    var controller = window.AbortController ? new AbortController() : null;
    var timer = controller ? setTimeout(function () { controller.abort(); }, TIMEOUT_MS) : null;
    busy = true;
    submit.disabled = true;
    form.setAttribute("aria-busy", "true");
    setStatus("", "Sending your request...");

    fetch(endpoint, {
      method: "POST",
      body: data,
      headers: { Accept: "application/json" },
      signal: controller ? controller.signal : undefined
    })
      .then(function (res) {
        // Formspree contract (as implemented by its official @formspree/core
        // client): success is a JSON object with a string "next" and no
        // "errors"/"error"; failures carry "errors": [{field?, code, message}]
        // and/or "error". Anything else is treated as a failure.
        return res.json().catch(function () { return null; }).then(function (body) {
          var isObj = body !== null && typeof body === "object";
          var hasErrors = isObj && (Array.isArray(body.errors) || typeof body.error === "string");
          if (res.ok && isObj && !hasErrors && typeof body.next === "string") return;
          var e = new Error("rejected");
          e.status = res.status;
          e.errors = isObj && Array.isArray(body.errors) ? body.errors : [];
          throw e;
        });
      })
      .then(function () {
        form.reset();
        setStatus("ok", "Thank you. Your request has been received, and we will reply by email.");
        status.focus();
      })
      .catch(function (e) {
        var msg = "Your request could not be sent.";
        var codes = (e && e.errors ? e.errors : []).map(function (x) { return x && x.code; });
        var fieldHit = null;
        (e && e.errors ? e.errors : []).forEach(function (x) {
          var el = x && x.field && form.elements[x.field];
          if (el && el.id && document.getElementById(el.id + "-err")) {
            fieldError(el, x.code === "TYPE_EMAIL" ? "Enter a valid email address, for example name@company.com." : "Please check this field.");
            if (!fieldHit) fieldHit = el;
          }
        });
        if (e && e.status === 429) msg = "Too many requests have been sent recently. Please wait a few minutes and try again.";
        else if (fieldHit) msg = "Please correct the highlighted fields and try again.";
        else if (codes.indexOf("FORM_NOT_FOUND") >= 0 || codes.indexOf("INACTIVE") >= 0 || codes.indexOf("PROJECT_NOT_FOUND") >= 0) msg = "The request form is temporarily unavailable.";
        else if (e && e.status >= 400 && e.status < 500) msg = "Your request was not accepted.";
        else if (e && e.name === "AbortError") msg = "The request timed out. Please try again.";
        setStatus("err", msg, mailtoHref(data));
        if (fieldHit) fieldHit.focus();
      })
      .then(function () {
        if (timer) clearTimeout(timer);
        busy = false;
        submit.disabled = false;
        form.removeAttribute("aria-busy");
      });
  });
})();
