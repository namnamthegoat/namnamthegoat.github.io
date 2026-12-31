/* Progressive-enhancement Gwern interactions:
 * 1. Light / Dark mode toggle (persisted in localStorage)
 * 2. Distraction-free Reader Mode toggle
 * 3. Instant live filter for /sitemap/
 * 4. Auto-generated collapsible Table of Contents on long entries
 * 5. Right-margin sidenotes promoted from Kramdown footnotes on wide viewports
 * 6. Interactive, scrollable, pinnable, draggable, nested link popups
 * 7. Full-viewport image-focus lightbox with keyboard navigation
 */
(function () {
  "use strict";

  /* ----------------------------------------------------------------------
   * 1. Theme Toggle
   * -------------------------------------------------------------------- */
  var themeButtons = Array.prototype.slice.call(
    document.querySelectorAll("#theme-toggle")
  );

  function currentTheme() {
    return document.documentElement.getAttribute("data-theme") === "dark"
      ? "dark"
      : "light";
  }

  function syncThemeLabels() {
    var nextLabel = currentTheme() === "dark" ? "Light" : "Dark";
    themeButtons.forEach(function (btn) {
      btn.textContent = nextLabel;
      btn.setAttribute("aria-pressed", currentTheme() === "dark" ? "true" : "false");
    });
  }

  function setTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      localStorage.setItem("nam_theme", theme);
    } catch (e) {
      /* ignore storage errors */
    }
    syncThemeLabels();
  }

  themeButtons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      setTheme(currentTheme() === "dark" ? "light" : "dark");
    });
  });
  syncThemeLabels();

  /* ----------------------------------------------------------------------
   * 2. Reader Mode Toggle
   * -------------------------------------------------------------------- */
  var readerBtn = document.getElementById("reader-toggle");
  var positionSidenotes = function () {};

  function setReaderMode(on) {
    if (on) {
      document.documentElement.setAttribute("data-reader", "on");
    } else {
      document.documentElement.removeAttribute("data-reader");
    }
    if (readerBtn) {
      readerBtn.textContent = on ? "Exit Reader" : "Reader";
      readerBtn.setAttribute("aria-pressed", on ? "true" : "false");
    }
    window.requestAnimationFrame(function () {
      positionSidenotes();
    });
  }

  if (readerBtn) {
    readerBtn.addEventListener("click", function () {
      var isOn = document.documentElement.getAttribute("data-reader") === "on";
      setReaderMode(!isOn);
    });
  }

  /* ----------------------------------------------------------------------
   * 3. Sitemap Instant Filter (/sitemap/)
   * -------------------------------------------------------------------- */
  var sitemapInput = document.getElementById("sitemap-filter");
  var sitemapStatus = document.getElementById("sitemap-filter-status");

  if (sitemapInput) {
    var filterItems = Array.prototype.slice.call(
      document.querySelectorAll("[data-filter-item]")
    );
    var filterSubs = Array.prototype.slice.call(
      document.querySelectorAll("[data-filter-sub]")
    );
    var filterGroups = Array.prototype.slice.call(
      document.querySelectorAll("[data-filter-group]")
    );
    var totalItems = filterItems.length;

    function applySitemapFilter() {
      var q = sitemapInput.value.trim().toLowerCase();
      var visible = 0;

      filterItems.forEach(function (li) {
        var hay = (li.getAttribute("data-filter-text") || "").toLowerCase();
        var match = !q || hay.indexOf(q) !== -1;
        li.hidden = !match;
        if (match) visible += 1;
      });

      filterSubs.forEach(function (sub) {
        var anyVisible = !!sub.querySelector("[data-filter-item]:not([hidden])");
        sub.hidden = !anyVisible;
      });

      filterGroups.forEach(function (grp) {
        var anyVisible = !!grp.querySelector("[data-filter-sub]:not([hidden])");
        grp.hidden = !anyVisible;
      });

      if (sitemapStatus) {
        sitemapStatus.textContent = q
          ? "showing " + visible + " of " + totalItems
          : "";
      }
    }

    sitemapInput.addEventListener("input", applySitemapFilter);
    sitemapInput.addEventListener("search", applySitemapFilter);
  }

  /* ----------------------------------------------------------------------
   * 4. Auto-generated Collapsible Table of Contents
   * -------------------------------------------------------------------- */
  var entryBody = document.querySelector(".entry-body");
  var tocMount = document.getElementById("gw-toc");

  if (entryBody && tocMount) {
    var headings = Array.prototype.slice.call(
      entryBody.querySelectorAll("h2, h3")
    );
    if (headings.length >= 2) {
      var details = document.createElement("details");
      details.open = true;

      var summary = document.createElement("summary");
      summary.textContent = "Contents";
      details.appendChild(summary);

      var list = document.createElement("ol");
      headings.forEach(function (h, idx) {
        if (!h.id) {
          var slug = h.textContent
            .toLowerCase()
            .trim()
            .replace(/[^a-z0-9\s-]/g, "")
            .replace(/\s+/g, "-")
            .slice(0, 48);
          h.id = slug ? "sec-" + slug : "sec-" + (idx + 1);
        }
        var li = document.createElement("li");
        if (h.tagName.toLowerCase() === "h3") {
          li.className = "toc-h3";
        }
        var a = document.createElement("a");
        a.href = "#" + h.id;
        a.textContent = h.textContent.trim();
        li.appendChild(a);
        list.appendChild(li);
      });

      details.appendChild(list);
      tocMount.appendChild(details);
      tocMount.hidden = false;
    }
  }

  /* ----------------------------------------------------------------------
   * 5. Right-Margin Sidenotes (wide viewports >= 1260px)
   * -------------------------------------------------------------------- */
  var sidenoteCol = document.getElementById("sidenote-column");
  var footnotesBox = entryBody ? entryBody.querySelector(".footnotes") : null;
  var WIDE_MQ = window.matchMedia("(min-width: 1260px)");
  var sidenotePairs = [];

  function clearSidenotes() {
    if (!sidenoteCol) return;
    sidenoteCol.innerHTML = "";
    sidenotePairs = [];
    document.body.classList.remove("sidenotes-active");
    if (entryBody) {
      Array.prototype.slice
        .call(entryBody.querySelectorAll("sup a.footnote.is-highlighted"))
        .forEach(function (el) {
          el.classList.remove("is-highlighted");
        });
    }
  }

  function buildSidenotes() {
    if (!sidenoteCol || !footnotesBox || !entryBody) return;
    if (!WIDE_MQ.matches) {
      clearSidenotes();
      return;
    }

    var fnItems = Array.prototype.slice.call(
      footnotesBox.querySelectorAll("ol > li")
    );
    if (fnItems.length === 0) {
      clearSidenotes();
      return;
    }

    sidenoteCol.innerHTML = "";
    sidenotePairs = [];

    fnItems.forEach(function (li, idx) {
      var num = idx + 1;
      var fnId = li.id || "";
      var anchor = fnId
        ? entryBody.querySelector('sup a[href="#' + CSS.escape(fnId) + '"]')
        : null;
      if (!anchor) return;

      var card = document.createElement("aside");
      card.className = "sidenote-card";
      card.dataset.fnNum = String(num);

      var badge = document.createElement("span");
      badge.className = "sidenote-num";
      badge.textContent = num + ".";
      card.appendChild(badge);

      var contentClone = li.cloneNode(true);
      Array.prototype.slice
        .call(contentClone.querySelectorAll(".reversefootnote"))
        .forEach(function (rev) {
          rev.remove();
        });
      while (contentClone.firstChild) {
        card.appendChild(contentClone.firstChild);
      }

      function highlightOn() {
        anchor.classList.add("is-highlighted");
        card.classList.add("is-highlighted");
      }
      function highlightOff() {
        anchor.classList.remove("is-highlighted");
        card.classList.remove("is-highlighted");
      }
      anchor.addEventListener("mouseenter", highlightOn);
      anchor.addEventListener("mouseleave", highlightOff);
      anchor.addEventListener("focus", highlightOn);
      anchor.addEventListener("blur", highlightOff);
      card.addEventListener("mouseenter", highlightOn);
      card.addEventListener("mouseleave", highlightOff);

      sidenoteCol.appendChild(card);
      sidenotePairs.push({ anchor: anchor, card: card });
    });

    if (sidenotePairs.length > 0) {
      document.body.classList.add("sidenotes-active");
      positionSidenotes();
    }
  }

  positionSidenotes = function () {
    if (!sidenoteCol || sidenotePairs.length === 0 || !WIDE_MQ.matches) return;
    var colRect = sidenoteCol.getBoundingClientRect();
    var lastBottom = 0;
    var minGap = 14;

    sidenotePairs.forEach(function (pair) {
      var targetTop =
        pair.anchor.getBoundingClientRect().top - colRect.top - 4;
      var top = Math.max(targetTop, lastBottom);
      pair.card.style.top = Math.round(top) + "px";
      lastBottom = top + pair.card.offsetHeight + minGap;
    });

    sidenoteCol.style.minHeight = Math.ceil(lastBottom) + "px";
  };

  if (sidenoteCol && footnotesBox) {
    buildSidenotes();
    var resizeTimer = null;
    window.addEventListener("resize", function () {
      window.clearTimeout(resizeTimer);
      resizeTimer = window.setTimeout(function () {
        if (WIDE_MQ.matches) {
          if (sidenotePairs.length === 0) {
            buildSidenotes();
          } else {
            positionSidenotes();
          }
        } else {
          clearSidenotes();
        }
      }, 120);
    });
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(positionSidenotes);
    }
    window.addEventListener("load", positionSidenotes);
    if (entryBody) {
      Array.prototype.slice
        .call(entryBody.querySelectorAll("img"))
        .forEach(function (img) {
          if (!img.complete) {
            img.addEventListener("load", positionSidenotes);
          }
        });
    }
  }

  /* ----------------------------------------------------------------------
   * 6. Interactive Nested Link Popups (scrollable, pinnable, draggable)
   * -------------------------------------------------------------------- */
  var CAN_HOVER = window.matchMedia("(hover: hover) and (pointer: fine)");
  var popupStack = [];
  var previewCache = {};
  var zCounter = 900;
  var hoverTimer = null;
  var MAX_POPUP_DEPTH = 3;

  function isPreviewableLink(a) {
    if (!a || !a.getAttribute) return false;
    var rawHref = a.getAttribute("href") || "";
    if (
      !rawHref.startsWith("/") ||
      rawHref.startsWith("//") ||
      rawHref.startsWith("/assets/") ||
      rawHref === "/sitemap.xml" ||
      rawHref === "/sitemap/" ||
      rawHref === "/"
    ) {
      return false;
    }
    if (a.closest(".gw-nav") || a.closest(".gw-toc") || a.closest(".gw-popup-bar")) {
      return false;
    }
    if (
      a.classList.contains("footnote") ||
      a.classList.contains("reversefootnote") ||
      a.classList.contains("picture-link")
    ) {
      return false;
    }
    var cleanTarget = rawHref.split("#")[0].split("?")[0];
    if (cleanTarget === window.location.pathname) return false;
    return true;
  }

  function fetchPreview(url) {
    if (previewCache[url]) return Promise.resolve(previewCache[url]);
    return fetch(url, { credentials: "same-origin" })
      .then(function (resp) {
        if (!resp.ok) throw new Error("not ok");
        return resp.text();
      })
      .then(function (htmlText) {
        var doc = new DOMParser().parseFromString(htmlText, "text/html");
        var h1 = doc.querySelector("main h1");
        var metaEl =
          doc.querySelector("#page-metadata .gw-meta-row") ||
          doc.querySelector("main .page-lead");
        var bodyEl =
          doc.querySelector(".entry-body") ||
          doc.querySelector("main .prose");
        var bodyHtml = bodyEl ? bodyEl.innerHTML : "";
        var data = {
          url: url,
          title: h1 ? h1.textContent.trim() : url,
          meta: metaEl ? metaEl.textContent.replace(/\s+/g, " ").trim() : "",
          bodyHtml: bodyHtml
        };
        previewCache[url] = data;
        return data;
      });
  }

  function removePopup(entry) {
    if (!entry) return;
    window.clearTimeout(entry.closeTimer);
    // Close any unpinned descendants
    popupStack
      .filter(function (p) {
        return p.parent === entry && !p.pinned;
      })
      .slice()
      .forEach(removePopup);
    if (entry.el && entry.el.parentNode) {
      entry.el.parentNode.removeChild(entry.el);
    }
    var idx = popupStack.indexOf(entry);
    if (idx !== -1) popupStack.splice(idx, 1);
  }

  function isSubtreeHovered(entry) {
    if (entry.el.matches(":hover") || entry.anchor.matches(":hover")) return true;
    return popupStack.some(function (child) {
      return child.parent === entry && (child.pinned || isSubtreeHovered(child));
    });
  }

  function scheduleClose(entry) {
    if (!entry || entry.pinned) return;
    window.clearTimeout(entry.closeTimer);
    entry.closeTimer = window.setTimeout(function () {
      if (!entry.pinned && !isSubtreeHovered(entry)) {
        removePopup(entry);
        if (entry.parent && !entry.parent.pinned) {
          scheduleClose(entry.parent);
        }
      }
    }, 220);
  }

  function bringToFront(entry) {
    zCounter += 1;
    entry.el.style.zIndex = String(zCounter);
  }

  function makeDraggable(entry, handle) {
    var dragging = false;
    var startX = 0;
    var startY = 0;
    var origLeft = 0;
    var origTop = 0;

    handle.addEventListener("mousedown", function (evt) {
      if (evt.button !== 0 || evt.target.closest("button, a")) return;
      if (!entry.pinned) return;
      dragging = true;
      startX = evt.clientX;
      startY = evt.clientY;
      var rect = entry.el.getBoundingClientRect();
      origLeft = rect.left;
      origTop = rect.top;
      bringToFront(entry);
      evt.preventDefault();
    });

    window.addEventListener("mousemove", function (evt) {
      if (!dragging) return;
      var nx = Math.max(8, Math.min(window.innerWidth - 100, origLeft + (evt.clientX - startX)));
      var ny = Math.max(8, Math.min(window.innerHeight - 60, origTop + (evt.clientY - startY)));
      entry.el.style.left = Math.round(nx) + "px";
      entry.el.style.top = Math.round(ny) + "px";
    });

    window.addEventListener("mouseup", function () {
      dragging = false;
    });
  }

  function openPopup(data, anchor, parentEntry) {
    // If already open for same URL & anchor, just focus it
    var existing = popupStack.find(function (p) {
      return p.url === data.url && p.anchor === anchor;
    });
    if (existing) {
      bringToFront(existing);
      return;
    }

    // Close unpinned sibling popups at same parent level
    popupStack
      .filter(function (p) {
        return p.parent === parentEntry && !p.pinned;
      })
      .slice()
      .forEach(removePopup);

    var depth = parentEntry ? parentEntry.depth + 1 : 0;
    if (depth >= MAX_POPUP_DEPTH) return;

    var el = document.createElement("div");
    el.className = "gw-popup";
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-label", "Preview: " + data.title);
    zCounter += 1;
    el.style.zIndex = String(zCounter);

    var bar = document.createElement("div");
    bar.className = "gw-popup-bar";

    var titleLink = document.createElement("a");
    titleLink.className = "gw-popup-title";
    titleLink.href = data.url;
    titleLink.textContent = data.title;
    bar.appendChild(titleLink);

    var actions = document.createElement("div");
    actions.className = "gw-popup-actions";

    var pinBtn = document.createElement("button");
    pinBtn.type = "button";
    pinBtn.className = "gw-popup-btn";
    pinBtn.textContent = "Pin";
    pinBtn.setAttribute("aria-label", "Pin preview window");
    actions.appendChild(pinBtn);

    var closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "gw-popup-btn gw-popup-close";
    closeBtn.innerHTML = "&times;";
    closeBtn.setAttribute("aria-label", "Close preview window");
    actions.appendChild(closeBtn);

    bar.appendChild(actions);
    el.appendChild(bar);

    if (data.meta) {
      var metaDiv = document.createElement("div");
      metaDiv.className = "gw-popup-meta";
      metaDiv.textContent = data.meta;
      el.appendChild(metaDiv);
    }

    var body = document.createElement("div");
    body.className = "gw-popup-body prose";
    body.innerHTML = data.bodyHtml || "<p><em>No preview text available.</em></p>";
    el.appendChild(body);

    var rect = anchor.getBoundingClientRect();
    var pw = Math.min(480, window.innerWidth - 24);
    var offset = depth * 22;
    var left = Math.min(Math.max(12, rect.left + offset), window.innerWidth - pw - 12);
    var top = rect.bottom + 8;
    if (top + 320 > window.innerHeight && rect.top > 260) {
      top = Math.max(12, rect.top - 340);
    }
    el.style.width = Math.round(pw) + "px";
    el.style.left = Math.round(left) + "px";
    el.style.top = Math.round(top) + "px";

    document.body.appendChild(el);
    window.requestAnimationFrame(function () {
      el.classList.add("is-visible");
    });

    var entry = {
      el: el,
      url: data.url,
      anchor: anchor,
      parent: parentEntry || null,
      depth: depth,
      pinned: false,
      closeTimer: null
    };
    popupStack.push(entry);

    pinBtn.addEventListener("click", function () {
      entry.pinned = !entry.pinned;
      el.classList.toggle("is-pinned", entry.pinned);
      pinBtn.textContent = entry.pinned ? "Unpin" : "Pin";
      pinBtn.setAttribute("aria-pressed", entry.pinned ? "true" : "false");
      if (entry.pinned) window.clearTimeout(entry.closeTimer);
    });

    closeBtn.addEventListener("click", function () {
      entry.pinned = false;
      removePopup(entry);
    });

    el.addEventListener("mouseenter", function () {
      window.clearTimeout(entry.closeTimer);
      if (entry.parent) window.clearTimeout(entry.parent.closeTimer);
    });

    el.addEventListener("mouseleave", function () {
      scheduleClose(entry);
    });

    el.addEventListener("mousedown", function () {
      bringToFront(entry);
    });

    makeDraggable(entry, bar);
  }

  if (CAN_HOVER.matches) {
    document.addEventListener("mouseover", function (evt) {
      var a = evt.target && evt.target.closest ? evt.target.closest("a") : null;
      if (!isPreviewableLink(a)) return;

      var parentEl = a.closest(".gw-popup");
      var parentEntry = parentEl
        ? popupStack.find(function (p) {
            return p.el === parentEl;
          }) || null
        : null;

      // Cancel close timer if re-entering an already-open trigger
      popupStack.forEach(function (p) {
        if (p.anchor === a) window.clearTimeout(p.closeTimer);
      });

      window.clearTimeout(hoverTimer);
      var targetUrl = a.getAttribute("href").split("#")[0];
      hoverTimer = window.setTimeout(function () {
        if (!a.matches(":hover")) return;
        fetchPreview(targetUrl)
          .then(function (data) {
            if (a.matches(":hover")) openPopup(data, a, parentEntry);
          })
          .catch(function () {
            /* fail silently */
          });
      }, 260);
    });

    document.addEventListener("mouseout", function (evt) {
      var a = evt.target && evt.target.closest ? evt.target.closest("a") : null;
      if (!a) return;
      window.clearTimeout(hoverTimer);
      popupStack.forEach(function (p) {
        if (p.anchor === a) scheduleClose(p);
      });
    });
  }

  /* ----------------------------------------------------------------------
   * 7. Gwern image-focus Lightbox
   * -------------------------------------------------------------------- */
  var lightboxItems = [];
  var lightboxIndex = -1;
  var lightboxEl = null;
  var lbImg = null;
  var lbCaption = null;
  var lbCounter = null;
  var lbOpenRaw = null;
  var lbPrev = null;
  var lbNext = null;

  function collectLightboxTargets() {
    var nodes = Array.prototype.slice.call(
      document.querySelectorAll(".picture-card img, .prose figure img")
    );
    return nodes.map(function (img) {
      var fig = img.closest("figure");
      var capEl = fig ? fig.querySelector("figcaption") : null;
      var linkEl = img.closest("a");
      return {
        src: (linkEl && linkEl.getAttribute("href")) || img.currentSrc || img.src,
        alt: img.getAttribute("alt") || "",
        caption: capEl ? capEl.textContent.trim() : ""
      };
    });
  }

  function ensureLightbox() {
    if (lightboxEl) return;
    lightboxEl = document.createElement("div");
    lightboxEl.className = "gw-lightbox";
    lightboxEl.setAttribute("role", "dialog");
    lightboxEl.setAttribute("aria-modal", "true");
    lightboxEl.setAttribute("aria-label", "Image viewer");
    lightboxEl.hidden = true;

    lightboxEl.innerHTML =
      '<div class="gw-lightbox-top">' +
      '  <span class="gw-lightbox-counter" id="gw-lb-counter"></span>' +
      '  <div class="gw-lightbox-controls">' +
      '    <a class="gw-lightbox-raw" id="gw-lb-raw" target="_blank" rel="noopener">Open raw</a>' +
      '    <button type="button" class="gw-lightbox-btn" id="gw-lb-close" aria-label="Close image viewer">&times;</button>' +
      '  </div>' +
      '</div>' +
      '<div class="gw-lightbox-stage">' +
      '  <button type="button" class="gw-lightbox-nav gw-lightbox-prev" id="gw-lb-prev" aria-label="Previous image">&larr;</button>' +
      '  <img class="gw-lightbox-img" id="gw-lb-img" alt="">' +
      '  <button type="button" class="gw-lightbox-nav gw-lightbox-next" id="gw-lb-next" aria-label="Next image">&rarr;</button>' +
      '</div>' +
      '<div class="gw-lightbox-caption" id="gw-lb-caption"></div>';

    document.body.appendChild(lightboxEl);
    lbImg = lightboxEl.querySelector("#gw-lb-img");
    lbCaption = lightboxEl.querySelector("#gw-lb-caption");
    lbCounter = lightboxEl.querySelector("#gw-lb-counter");
    lbOpenRaw = lightboxEl.querySelector("#gw-lb-raw");
    lbPrev = lightboxEl.querySelector("#gw-lb-prev");
    lbNext = lightboxEl.querySelector("#gw-lb-next");

    lightboxEl.querySelector("#gw-lb-close").addEventListener("click", closeLightbox);
    lbPrev.addEventListener("click", function (e) {
      e.stopPropagation();
      stepLightbox(-1);
    });
    lbNext.addEventListener("click", function (e) {
      e.stopPropagation();
      stepLightbox(1);
    });
    lightboxEl.addEventListener("click", function (e) {
      if (e.target === lightboxEl || e.target.classList.contains("gw-lightbox-stage")) {
        closeLightbox();
      }
    });
  }

  function showLightboxIndex(idx) {
    if (!lightboxItems.length) return;
    lightboxIndex = (idx + lightboxItems.length) % lightboxItems.length;
    var item = lightboxItems[lightboxIndex];
    lbImg.src = item.src;
    lbImg.alt = item.alt;
    lbOpenRaw.href = item.src;
    lbCaption.textContent = item.caption || "";
    lbCaption.hidden = !item.caption;
    lbCounter.textContent = lightboxIndex + 1 + " / " + lightboxItems.length;
    var multi = lightboxItems.length > 1;
    lbPrev.hidden = !multi;
    lbNext.hidden = !multi;
  }

  function openLightbox(src) {
    ensureLightbox();
    lightboxItems = collectLightboxTargets();
    var idx = lightboxItems.findIndex(function (it) {
      return it.src === src;
    });
    if (idx === -1) return;
    showLightboxIndex(idx);
    lightboxEl.hidden = false;
    document.body.classList.add("lightbox-open");
  }

  function stepLightbox(delta) {
    if (lightboxEl && !lightboxEl.hidden) {
      showLightboxIndex(lightboxIndex + delta);
    }
  }

  function closeLightbox() {
    if (!lightboxEl || lightboxEl.hidden) return;
    lightboxEl.hidden = true;
    lbImg.src = "";
    document.body.classList.remove("lightbox-open");
  }

  document.addEventListener("click", function (evt) {
    if (evt.metaKey || evt.ctrlKey || evt.shiftKey || evt.altKey || evt.button !== 0) {
      return;
    }
    var img = evt.target && evt.target.closest ? evt.target.closest(".picture-card img, .prose figure img") : null;
    if (!img) return;
    var link = img.closest("a");
    var src = (link && link.getAttribute("href")) || img.currentSrc || img.src;
    if (src) {
      evt.preventDefault();
      openLightbox(src);
    }
  });

  document.addEventListener("keydown", function (evt) {
    if (evt.key === "Escape") {
      if (lightboxEl && !lightboxEl.hidden) {
        closeLightbox();
        return;
      }
      if (popupStack.length > 0) {
        var top = popupStack[popupStack.length - 1];
        top.pinned = false;
        removePopup(top);
      }
    } else if (lightboxEl && !lightboxEl.hidden) {
      if (evt.key === "ArrowLeft") stepLightbox(-1);
      if (evt.key === "ArrowRight") stepLightbox(1);
    }
  });
})();
