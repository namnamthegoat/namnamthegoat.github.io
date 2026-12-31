---
layout: section
title: "Site Index"
description: "Complete directory of sections, essays, notes, math scratchpads, and pages."
permalink: /sitemap/
wide: true
---
{% assign all_entries = "" | split: "" %}
{% assign total_words = 0 %}
{% for item in site.blogs %}
  {% assign all_entries = all_entries | push: item %}
  {% assign w = item.content | strip_html | number_of_words %}
  {% assign total_words = total_words | plus: w %}
{% endfor %}
{% for item in site.unfinished %}
  {% assign all_entries = all_entries | push: item %}
  {% assign w = item.content | strip_html | number_of_words %}
  {% assign total_words = total_words | plus: w %}
{% endfor %}
{% for item in site.notes %}
  {% assign all_entries = all_entries | push: item %}
  {% assign w = item.content | strip_html | number_of_words %}
  {% assign total_words = total_words | plus: w %}
{% endfor %}
{% for item in site.projects %}
  {% assign all_entries = all_entries | push: item %}
  {% assign w = item.content | strip_html | number_of_words %}
  {% assign total_words = total_words | plus: w %}
{% endfor %}
{% for item in site.math %}
  {% assign all_entries = all_entries | push: item %}
  {% assign w = item.content | strip_html | number_of_words %}
  {% assign total_words = total_words | plus: w %}
{% endfor %}
{% for item in site.reading %}
  {% assign all_entries = all_entries | push: item %}
  {% assign w = item.content | strip_html | number_of_words %}
  {% assign total_words = total_words | plus: w %}
{% endfor %}
{% assign dated_all = all_entries | where_exp: "item", "item.date != nil" | sort: "date" | reverse %}
{% assign latest_entry = dated_all | first %}

{% assign picture_files = "" | split: "" %}
{% for file in site.static_files %}
  {% if file.path contains "/assets/pictures/" %}
    {% assign ext = file.extname | downcase %}
    {% if ext == ".png" or ext == ".jpg" or ext == ".jpeg" or ext == ".gif" or ext == ".webp" or ext == ".avif" %}
      {% assign picture_files = picture_files | push: file %}
    {% endif %}
  {% endif %}
{% endfor %}

<div class="gw-sitemap-wrap">
  <div class="gw-sitemap-stats">
    <span><strong>{{ all_entries.size }}</strong> entries</span>
    <span class="meta-dot">&middot;</span>
    <span><strong>{{ total_words }}</strong> words</span>
    <span class="meta-dot">&middot;</span>
    <span><strong>{{ picture_files.size }}</strong> pictures</span>
    {% if latest_entry %}
      <span class="meta-dot">&middot;</span>
      <span>updated <strong>{{ latest_entry.date | date: "%Y-%m-%d" }}</strong></span>
    {% endif %}
  </div>

  <div class="gw-sitemap-filter">
    <input type="search" id="sitemap-filter" placeholder="Filter index by title, section, or description…" autocomplete="off" aria-label="Filter site index">
    <span id="sitemap-filter-status" class="gw-sitemap-filter-status" aria-live="polite"></span>
  </div>

  <div class="gw-sitemap-grid">
    {% assign ui_sections = site.data.sections.sections %}

    <section class="gw-sitemap-group" data-filter-group>
      <h2 class="gw-sitemap-group-title"><a href="{{ ui_sections.writings.url }}">{{ ui_sections.writings.title | escape }}</a></h2>
      {% for pair in ui_sections.writings.subsections %}
        {% assign sub = pair[1] %}
        {% assign items = site[sub.collection] | where_exp: "item", "item.date != nil" | sort: "date" | reverse %}
        {% assign undated = site[sub.collection] | where_exp: "item", "item.date == nil" | sort: "title" %}
        <div class="gw-sitemap-sub" data-filter-sub>
          <h3 class="gw-sitemap-sub-title">
            <a href="{{ sub.url }}">{{ sub.title | escape }}</a>
            <span class="gw-sitemap-count">({{ site[sub.collection].size }})</span>
          </h3>
          <ul class="gw-sitemap-list">
            {% for entry in items %}
              {% assign ew = entry.content | strip_html | number_of_words %}
              {% assign ftext = entry.title | append: " " | append: sub.title | append: " " | append: entry.description | append: " " | append: entry.tags | downcase %}
              <li class="gw-sitemap-item" data-filter-item data-filter-text="{{ ftext | escape }}">
                <time datetime="{{ entry.date | date_to_xmlschema }}">{{ entry.date | date: "%Y-%m-%d" }}</time>
                <div class="gw-sitemap-item-body">
                  <a href="{{ entry.url }}">{{ entry.title | escape }}</a>
                  <span class="gw-sitemap-words">{{ ew }}w</span>
                  {% if entry.description and entry.description != "" %}
                    <div class="gw-sitemap-desc">{{ entry.description | escape }}</div>
                  {% endif %}
                </div>
              </li>
            {% endfor %}
            {% for entry in undated %}
              {% assign ew = entry.content | strip_html | number_of_words %}
              {% assign ftext = entry.title | append: " " | append: sub.title | append: " " | append: entry.description | append: " " | append: entry.tags | downcase %}
              <li class="gw-sitemap-item" data-filter-item data-filter-text="{{ ftext | escape }}">
                <time>&mdash;</time>
                <div class="gw-sitemap-item-body">
                  <a href="{{ entry.url }}">{{ entry.title | escape }}</a>
                  <span class="gw-sitemap-words">{{ ew }}w</span>
                  {% if entry.description and entry.description != "" %}
                    <div class="gw-sitemap-desc">{{ entry.description | escape }}</div>
                  {% endif %}
                </div>
              </li>
            {% endfor %}
          </ul>
        </div>
      {% endfor %}
    </section>

    <section class="gw-sitemap-group" data-filter-group>
      <h2 class="gw-sitemap-group-title"><a href="{{ ui_sections.study.url }}">{{ ui_sections.study.title | escape }}</a></h2>
      {% for pair in ui_sections.study.subsections %}
        {% assign sub = pair[1] %}
        {% assign items = site[sub.collection] | where_exp: "item", "item.date != nil" | sort: "date" | reverse %}
        {% assign undated = site[sub.collection] | where_exp: "item", "item.date == nil" | sort: "title" %}
        <div class="gw-sitemap-sub" data-filter-sub>
          <h3 class="gw-sitemap-sub-title">
            <a href="{{ sub.url }}">{{ sub.title | escape }}</a>
            <span class="gw-sitemap-count">({{ site[sub.collection].size }})</span>
          </h3>
          <ul class="gw-sitemap-list">
            {% for entry in items %}
              {% assign ew = entry.content | strip_html | number_of_words %}
              {% assign ftext = entry.title | append: " " | append: sub.title | append: " " | append: entry.description | append: " " | append: entry.tags | downcase %}
              <li class="gw-sitemap-item" data-filter-item data-filter-text="{{ ftext | escape }}">
                <time datetime="{{ entry.date | date_to_xmlschema }}">{{ entry.date | date: "%Y-%m-%d" }}</time>
                <div class="gw-sitemap-item-body">
                  <a href="{{ entry.url }}">{{ entry.title | escape }}</a>
                  <span class="gw-sitemap-words">{{ ew }}w</span>
                  {% if entry.description and entry.description != "" %}
                    <div class="gw-sitemap-desc">{{ entry.description | escape }}</div>
                  {% endif %}
                </div>
              </li>
            {% endfor %}
            {% for entry in undated %}
              {% assign ew = entry.content | strip_html | number_of_words %}
              {% assign ftext = entry.title | append: " " | append: sub.title | append: " " | append: entry.description | append: " " | append: entry.tags | downcase %}
              <li class="gw-sitemap-item" data-filter-item data-filter-text="{{ ftext | escape }}">
                <time>&mdash;</time>
                <div class="gw-sitemap-item-body">
                  <a href="{{ entry.url }}">{{ entry.title | escape }}</a>
                  <span class="gw-sitemap-words">{{ ew }}w</span>
                  {% if entry.description and entry.description != "" %}
                    <div class="gw-sitemap-desc">{{ entry.description | escape }}</div>
                  {% endif %}
                </div>
              </li>
            {% endfor %}
          </ul>
        </div>
      {% endfor %}

      <div class="gw-sitemap-sub" data-filter-sub>
        <h3 class="gw-sitemap-sub-title">Standalone Pages</h3>
        <ul class="gw-sitemap-list">
          <li class="gw-sitemap-item" data-filter-item data-filter-text="home index welcome">
            <time>&mdash;</time>
            <div class="gw-sitemap-item-body">
              <a href="/">Home</a>
              <div class="gw-sitemap-desc">Landing note and recent marginalia.</div>
            </div>
          </li>
          <li class="gw-sitemap-item" data-filter-item data-filter-text="about me bio links github">
            <time>&mdash;</time>
            <div class="gw-sitemap-item-body">
              <a href="/about/">About Me</a>
              <div class="gw-sitemap-desc">Bio and external links.</div>
            </div>
          </li>
          <li class="gw-sitemap-item" data-filter-item data-filter-text="cool pictures gallery images photos">
            <time>&mdash;</time>
            <div class="gw-sitemap-item-body">
              <a href="/pictures/">Cool Pictures</a>
              <span class="gw-sitemap-words">{{ picture_files.size }} imgs</span>
              <div class="gw-sitemap-desc">Masonry image shelf backed by assets/pictures/.</div>
            </div>
          </li>
        </ul>
      </div>
    </section>
  </div>

  <details class="gw-collapse gw-sitemap-chrono">
    <summary>Chronological Archive ({{ dated_all.size }} entries)</summary>
    <ul class="gw-sitemap-list gw-chrono-list">
      {% for entry in dated_all %}
        <li class="gw-sitemap-item">
          <time datetime="{{ entry.date | date_to_xmlschema }}">{{ entry.date | date: "%Y-%m-%d" }}</time>
          <div class="gw-sitemap-item-body">
            <span class="entry-section-tag">{{ entry.subsection | default: "entry" }}</span>
            <a href="{{ entry.url }}">{{ entry.title | escape }}</a>
          </div>
        </li>
      {% endfor %}
    </ul>
  </details>

  <p class="gw-sitemap-xml-note">Machine-readable XML sitemap: <a href="/sitemap.xml">/sitemap.xml</a></p>
</div>
