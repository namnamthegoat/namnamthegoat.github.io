---
layout: subsection
main_section: "personal"
subsection: "pictures"
permalink: /personal/pictures/
---
{% assign picture_files = "" | split: "" %}
{% for file in site.static_files %}
  {% if file.path contains "/assets/pictures/" %}
    {% assign ext = file.extname | downcase %}
    {% if ext == ".png" or ext == ".jpg" or ext == ".jpeg" or ext == ".gif" or ext == ".webp" or ext == ".avif" %}
      {% assign picture_files = picture_files | push: file %}
    {% endif %}
  {% endif %}
{% endfor %}

{% if picture_files.size == 0 %}
<div class="picture-empty-frame">
  <div class="picture-empty-title">[ picture archive // 0 images uploaded ]</div>
  <p class="picture-empty-note">Drop image files into <code>assets/pictures/</code> or flag a picture note in Obsidian.<br>Supported formats: <code>.png</code>, <code>.jpg</code>, <code>.jpeg</code>, <code>.gif</code>, <code>.webp</code>, <code>.avif</code> (optional captions via <code>_data/pictures.yml</code>).</p>
</div>
{% else %}
<div class="picture-grid">
  {% for file in picture_files %}
    {% assign meta = site.data.pictures | where: "filename", file.name | first %}
    <figure class="picture-card">
      <a class="picture-link" href="{{ file.path }}">
        <img src="{{ file.path }}" alt="{{ meta.caption | default: file.basename | escape }}" loading="lazy">
      </a>
      {% if meta.caption and meta.caption != "" %}
      <figcaption class="picture-caption">
        {{ meta.caption | escape }}{% if meta.date and meta.date != "" %} &middot; {{ meta.date }}{% endif %}
      </figcaption>
      {% elsif meta.date and meta.date != "" %}
      <figcaption class="picture-caption">{{ meta.date }}</figcaption>
      {% endif %}
    </figure>
  {% endfor %}
</div>
{% endif %}
