/* Djanki — progressive enhancement.
 *
 * Two jobs, both optional for reading a page:
 *   1. Give headings stable anchors and build the outline that tracks them.
 *   2. Turn same-origin link clicks into History API transitions, fetching the
 *      content region from the same URL the server would have rendered whole.
 *
 * Every link is a real URL. Disable this file and the wiki still works.
 */

(function () {
  "use strict";

  var FRAGMENT_HEADER = "X-Djanki-Fragment";

  /* ---------------------------------------------------------------------- *
   * Outline
   * ---------------------------------------------------------------------- */

  /** Turn heading text into a stable, URL-safe anchor. */
  function slugify(text) {
    var slug = text
      .normalize("NFC")
      .toLowerCase()
      .replace(/[^\p{L}\p{N}]+/gu, "-")
      .replace(/^-+|-+$/g, "");
    return slug || "section";
  }

  /** Build one outline entry for a heading. */
  function buildItem(heading) {
    var item = document.createElement("li");
    item.className = "outline__item outline__item--" + heading.tagName.toLowerCase();
    var link = document.createElement("a");
    link.className = "outline__link";
    link.href = "#" + heading.id;
    link.textContent = heading.textContent;
    item.appendChild(link);
    return item;
  }

  /** Fill every outline container with the page's current headings. */
  function renderOutlines(headings) {
    document.querySelectorAll("[data-outline-list]").forEach(function (list) {
      list.textContent = "";
      headings.forEach(function (heading) {
        list.appendChild(buildItem(heading));
      });
    });
  }

  /** Mark the link whose section currently occupies the reading position. */
  function trackCurrentSection(headings) {
    if (!("IntersectionObserver" in window)) {
      return;
    }
    var links = new Map();
    document.querySelectorAll(".outline__link").forEach(function (link) {
      links.set(link.getAttribute("href").slice(1), link);
    });
    if (links.size === 0) {
      return;
    }

    var visible = new Set();
    var observer = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            visible.add(entry.target.id);
          } else {
            visible.delete(entry.target.id);
          }
        });

        var currentId = null;
        for (var i = 0; i < headings.length; i += 1) {
          if (visible.has(headings[i].id)) {
            currentId = headings[i].id;
            break;
          }
        }
        if (currentId === null) {
          return;
        }
        links.forEach(function (link, id) {
          if (id === currentId) {
            link.setAttribute("aria-current", "true");
          } else {
            link.removeAttribute("aria-current");
          }
        });
      },
      { rootMargin: "-15% 0px -70% 0px", threshold: 0 }
    );
    headings.forEach(function (heading) {
      observer.observe(heading);
    });
  }

  /** Give headings ids and expose them through the outline containers. */
  function initOutline() {
    var body = document.querySelector("[data-page-body]");
    if (!body) {
      return;
    }

    var headings = Array.prototype.slice
      .call(body.querySelectorAll("h2, h3"))
      .filter(function (heading) {
        return heading.textContent.trim() !== "";
      });

    // Three headings is the point where an outline earns its place.
    if (headings.length < 3) {
      var disclosure = document.querySelector("[data-outline-disclosure]");
      if (disclosure) {
        disclosure.remove();
      }
      return;
    }

    var used = new Map();
    headings.forEach(function (heading) {
      var base = slugify(heading.textContent);
      var count = used.get(base) || 0;
      used.set(base, count + 1);
      heading.id = count === 0 ? base : base + "-" + (count + 1);
    });

    document.querySelectorAll(".doc--outlined").forEach(function (doc) {
      doc.classList.add("doc--has-outline");
    });

    renderOutlines(headings);
    trackCurrentSection(headings);

    var disclosure = document.querySelector("[data-outline-disclosure]");
    if (disclosure) {
      disclosure.hidden = false;
    }
  }

  /* ---------------------------------------------------------------------- *
   * History API navigation
   * ---------------------------------------------------------------------- */

  var inFlight = 0;

  /** Should this click be handled here instead of by the browser? */
  function isEligible(link, event) {
    if (!link || !link.href) {
      return false;
    }
    if (link.target && link.target !== "_self") {
      return false;
    }
    if (link.hasAttribute("download") || link.getAttribute("rel") === "external") {
      return false;
    }
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
      return false;
    }
    if (event.button !== 0) {
      return false;
    }
    var url = new URL(link.href, window.location.href);
    if (url.origin !== window.location.origin) {
      return false;
    }
    if (url.pathname === window.location.pathname && url.search === window.location.search) {
      return false; // same document: an in-page anchor
    }
    return true;
  }

  /** Keep the chrome consistent with the page that was just swapped in. */
  function syncChrome(path) {
    var current = new URL(path, window.location.origin);
    document.querySelectorAll(".nav-tree__link").forEach(function (link) {
      var href = new URL(link.href, window.location.href);
      if (href.pathname === current.pathname) {
        link.setAttribute("aria-current", "page");
      } else {
        link.removeAttribute("aria-current");
      }
    });

    var field = document.getElementById("site-search");
    if (field && current.pathname === "/search/") {
      field.value = current.searchParams.get("q") || "";
    }
  }

  /** Replace the content region and announce the change. */
  function swapContent(html, title) {
    var main = document.getElementById("content");
    if (!main) {
      return false;
    }
    main.innerHTML = html;
    document.title = title;

    var heading = main.querySelector("h1");
    var target = heading || main;
    target.setAttribute("tabindex", "-1");
    target.setAttribute("data-focus-target", "");
    target.focus({ preventScroll: true });

    var announcer = document.querySelector("[data-announcer]");
    if (announcer) {
      announcer.textContent = title;
    }
    return true;
  }

  /** Fetch one URL as a fragment and swap it in.
   *
   * The markup inserted below is this server's own template output for a URL
   * on this origin, fetched with the reader's credentials — the same bytes a
   * full page load would have parsed. Nothing third-party reaches innerHTML
   * here: the response must be same-origin and declared as HTML.
   */
  function navigate(url, push) {
    var token = ++inFlight;
    fetch(url, {
      headers: { "X-Djanki-Fragment": "1" },
      credentials: "same-origin",
      redirect: "follow",
    })
      .then(function (response) {
        if (!response.ok) {
          throw new Error("HTTP " + response.status);
        }
        var contentType = response.headers.get("content-type") || "";
        if (contentType.indexOf("text/html") === -1) {
          throw new Error("not HTML");
        }
        if (new URL(response.url || url).origin !== window.location.origin) {
          throw new Error("cross-origin response");
        }
        return response.text().then(function (html) {
          return { html: html, finalUrl: response.url || url, token: token };
        });
      })
      .then(function (result) {
        if (result.token !== inFlight) {
          return;
        }
        var doc = new DOMParser().parseFromString(result.html, "text/html");
        var fragment = doc.querySelector("[data-fragment]");
        if (!fragment) {
          window.location.assign(url);
          return;
        }
        var titleMeta = doc.querySelector('meta[name="djanki-title"]');
        var title = titleMeta ? titleMeta.getAttribute("content") : doc.title;
        if (!swapContent(fragment.innerHTML, title)) {
          window.location.assign(url);
          return;
        }
        if (push) {
          window.history.pushState({ djanki: true }, "", result.finalUrl);
        }
        syncChrome(result.finalUrl);
        initOutline();
        initPropertyRows();
        window.scrollTo(0, 0);
      })
      .catch(function () {
        window.location.assign(url);
      });
  }

  function initNavigation() {
    if (!window.fetch || !window.history.pushState || !window.DOMParser) {
      return; // an older browser gets ordinary page loads
    }

    window.history.replaceState({ djanki: true }, "", window.location.href);

    document.addEventListener("click", function (event) {
      var link = event.target.closest ? event.target.closest("a[href]") : null;
      if (!isEligible(link, event)) {
        return;
      }
      event.preventDefault();
      navigate(link.href, true);
    });

    window.addEventListener("popstate", function () {
      navigate(window.location.href, false);
    });
  }

  /* ---------------------------------------------------------------------- *
   * Property editor rows
   * ---------------------------------------------------------------------- */

  /** Append one blank category, alias or infobox row to the property editor. */
  function initPropertyRows() {
    document.querySelectorAll("[data-add-property-row]").forEach(function (button) {
      button.addEventListener("click", function () {
        var kind = button.getAttribute("data-add-property-row");
        var container = document.querySelector('[data-property-rows="' + kind + '"]');
        var template = document.querySelector(
          'template[data-property-template="' + kind + '"]'
        );
        if (!container || !template || !template.content.firstElementChild) {
          return;
        }
        var field = kind === "infobox" ? "infobox_key" : kind;
        var index = container.querySelectorAll('[name="' + field + '"]').length;
        var row = template.content.firstElementChild.cloneNode(true);
        row.querySelectorAll('input[type="checkbox"]').forEach(function (box) {
          box.value = String(index);
        });
        container.appendChild(row);
        var input = row.querySelector("input");
        if (input) {
          input.focus();
        }
      });
    });
  }

  /* ---------------------------------------------------------------------- *
   * Boot
   * ---------------------------------------------------------------------- */

  function init() {
    initOutline();
    initNavigation();
    initPropertyRows();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
