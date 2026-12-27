#!/usr/bin/env ruby
# frozen_string_literal: true

require "date"
require "digest"
require "fileutils"
require "json"
require "optparse"
require "pathname"
require "set"
require "time"
require "yaml"

DEFAULT_VAULT = "/Users/namasyushetty/Documents/personale"
MANIFEST_FILENAME = ".obsidian-sync-manifest.json"
IMAGE_EXTENSIONS = %w[.png .jpg .jpeg .gif .webp .svg].freeze

SUBSECTIONS = {
  "blogs" => { dir: "_blogs", url_prefix: "/writings/blogs" },
  "unfinished" => { dir: "_unfinished", url_prefix: "/writings/unfinished" },
  "notes" => { dir: "_notes", url_prefix: "/writings/notes" },
  "projects" => { dir: "_projects", url_prefix: "/study/projects" },
  "math" => { dir: "_math", url_prefix: "/study/math" },
  "reading" => { dir: "_reading", url_prefix: "/study/reading" }
}.freeze

SUBSECTION_ALIASES = {
  "blogs" => "blogs",
  "blog" => "blogs",
  "essays" => "blogs",
  "writing" => "blogs",

  "unfinished" => "unfinished",
  "unfinished writings" => "unfinished",
  "drafts" => "unfinished",
  "wip" => "unfinished",

  "notes" => "notes",
  "general comments" => "notes",
  "general comments / notes" => "notes",
  "general comments/notes" => "notes",
  "comments" => "notes",
  "general" => "notes",
  "logs" => "notes",
  "quotes" => "notes",

  "projects" => "projects",
  "project" => "projects",

  "math" => "math",
  "maths" => "math",
  "math notes" => "math",
  "math commentary" => "math",
  "math notes / commentary" => "math",
  "math notes/commentary" => "math",

  "reading" => "reading",
  "reading lists" => "reading",
  "reading lists / book garden" => "reading",
  "reading lists/articles/book garden" => "reading",
  "books" => "reading",
  "book reviews" => "reading",
  "book garden" => "reading",
  "articles" => "reading",
  "clippings" => "reading",

  "pictures" => "pictures",
  "cool pictures" => "pictures"
}.freeze

class ObsidianSyncer
  attr_reader :options

  def initialize(options)
    @options = options
    @vault_root = File.expand_path(options[:vault])
    @repo_root = File.expand_path(options[:repo])
    @dry_run = options[:dry_run]
    @verbose = options[:verbose]
    @manifest_path = File.join(@repo_root, MANIFEST_FILENAME)
  end

  def run
    validate_paths!

    prev_manifest = load_manifest
    prev_files = Set.new(prev_manifest.fetch("files", []))

    vault_files = scan_vault
    md_files = vault_files.select { |f| f[:ext] == ".md" }
    asset_index = build_asset_index(vault_files)

    candidates = []
    excluded_count = 0

    md_files.each do |entry|
      parsed = parse_note(entry[:abs], entry[:rel])
      if parsed.nil?
        excluded_count += 1
        next
      end
      candidates << parsed
    end

    # First pass: resolve routing, prose emptiness (for pictures), and assign collision-safe slugs
    planned_notes = []
    used_note_targets = Set.new

    candidates.each do |note|
      pictures_mode = pictures_note?(note[:frontmatter])
      subsection = resolve_subsection(note[:frontmatter], note[:rel], pictures_mode)

      # Pre-strip matching heading to determine if prose exists for pictures-only notes
      title = resolve_title(note[:frontmatter], note[:body], note[:stem])
      body_no_h1 = strip_matching_leading_h1(note[:body], title)

      if pictures_mode && prose_after_stripping_embeds(body_no_h1).empty?
        planned_notes << note.merge(
          pictures_mode: true,
          emit_md: false,
          subsection: "pictures",
          title: title,
          body_no_h1: body_no_h1,
          dest_rel: nil,
          url: nil
        )
        next
      end

      target_subsection = pictures_mode ? "notes" : subsection
      meta = SUBSECTIONS.fetch(target_subsection)
      slug = assign_note_slug(note[:stem], note[:rel], meta[:dir], used_note_targets, prev_files)
      dest_rel = File.join(meta[:dir], "#{slug}.md")
      url = "#{meta[:url_prefix]}/#{slug}/"

      planned_notes << note.merge(
        pictures_mode: pictures_mode,
        emit_md: true,
        subsection: target_subsection,
        title: title,
        body_no_h1: body_no_h1,
        slug: slug,
        dest_rel: dest_rel,
        url: url
      )
    end

    # Build wikilink lookup index for emitted notes
    link_index = build_link_index(planned_notes)

    # Second pass: rewrite content, collect assets to copy, and build desired file outputs
    desired_files = {} # repo_rel => String (binary content)
    used_asset_targets = Set.new

    planned_notes.each do |note|
      body = note[:body_no_h1]
      transformed_body, has_math, copied_assets = transform_body(
        body,
        pictures_mode: note[:pictures_mode],
        asset_index: asset_index,
        link_index: link_index,
        used_asset_targets: used_asset_targets,
        prev_files: prev_files
      )

      copied_assets.each do |dest_rel, src_abs|
        desired_files[dest_rel] = File.binread(src_abs)
      end

      next unless note[:emit_md]

      frontmatter = build_output_frontmatter(
        note[:frontmatter],
        title: note[:title],
        abs_path: note[:abs],
        has_math: has_math
      )

      rendered_md = serialize_note(frontmatter, transformed_body)
      desired_files[note[:dest_rel]] = rendered_md.encode("UTF-8")
    end

    apply_or_report(desired_files, prev_files, planned_notes.size, excluded_count)
  end

  private

  def validate_paths!
    unless File.directory?(@vault_root)
      abort "Error: Vault directory does not exist: #{@vault_root}"
    end
    unless File.directory?(@repo_root)
      abort "Error: Repository directory does not exist: #{@repo_root}"
    end
  end

  def load_manifest
    return { "version" => 1, "files" => [] } unless File.file?(@manifest_path)

    data = JSON.parse(File.read(@manifest_path, encoding: "utf-8"))
    return { "version" => 1, "files" => [] } unless data.is_a?(Hash) && data["files"].is_a?(Array)

    data
  rescue JSON::ParserError => e
    warn "Warning: Could not parse #{MANIFEST_FILENAME} (#{e.message}); treating manifest as empty."
    { "version" => 1, "files" => [] }
  end

  def scan_vault
    entries = []
    vault_pn = Pathname.new(@vault_root)

    walk_dir(@vault_root) do |abs_path|
      rel_pn = Pathname.new(abs_path).relative_path_from(vault_pn)
      rel_str = rel_pn.to_s.tr("\\", "/")
      ext = File.extname(abs_path).downcase
      entries << {
        abs: abs_path,
        rel: rel_str,
        basename: File.basename(abs_path),
        stem: File.basename(abs_path, File.extname(abs_path)),
        ext: ext
      }
    end

    entries.sort_by { |e| e[:rel] }
  end

  def walk_dir(dir, &block)
    Dir.children(dir).sort.each do |child|
      next if child.start_with?(".")

      full = File.join(dir, child)
      if File.directory?(full) && !File.symlink?(full)
        walk_dir(full, &block)
      elsif File.file?(full)
        block.call(full)
      end
    end
  end

  def build_asset_index(vault_files)
    by_rel = {}
    by_basename = {}

    vault_files.each do |f|
      next if f[:ext] == ".md"

      by_rel[f[:rel].downcase] = f
      by_basename[f[:basename].downcase] ||= f
    end

    { by_rel: by_rel, by_basename: by_basename }
  end

  def parse_note(abs_path, rel_path)
    raw = File.read(abs_path, encoding: "bom|utf-8")
    normalized = raw.encode("UTF-8", invalid: :replace, undef: :replace, replace: "\uFFFD")
    normalized = normalized.gsub("\r\n", "\n").gsub("\r", "\n")

    match = normalized.match(/\A---\s*\n(.*?)\n---\s*(?:\n|\z)/m)
    unless match
      # Also handle empty frontmatter `---\n---`
      empty_match = normalized.match(/\A---\s*\n---\s*(?:\n|\z)/m)
      return nil unless empty_match

      return nil
    end

    yaml_text = match[1]
    body = normalized[match[0].length..] || ""

    begin
      fm = YAML.safe_load(yaml_text, permitted_classes: [Date, Time], aliases: true)
    rescue Psych::Exception => e
      warn "Warning: Skipping #{rel_path} due to invalid YAML frontmatter: #{e.message}"
      return nil
    end

    return nil unless fm.is_a?(Hash)
    return nil unless publish_flagged?(fm)

    {
      abs: abs_path,
      rel: rel_path,
      stem: File.basename(rel_path, ".md"),
      rel_stem: rel_path.sub(/\.md\z/i, ""),
      frontmatter: fm,
      body: body
    }
  end

  def truthy_flag?(val)
    return true if val == true
    return false if val == false || val.nil?
    return true if val.is_a?(String) && val.strip.match?(/\A(?:true|yes)\z/i)

    false
  end

  def publish_flagged?(fm)
    if fm.key?("publish")
      truthy_flag?(fm["publish"])
    elsif fm.key?("site_publish")
      truthy_flag?(fm["site_publish"])
    else
      false
    end
  end

  def pictures_note?(fm)
    return true if truthy_flag?(fm["pictures"])

    raw = explicit_subsection_value(fm)
    return false if raw.nil?

    normalized = raw.strip.downcase.gsub(/\s+/, " ")
    SUBSECTION_ALIASES[normalized] == "pictures"
  end

  def explicit_subsection_value(fm)
    sub = fm["subsection"]
    return sub.to_s unless sub.nil? || sub.to_s.strip.empty?

    sec = fm["section"]
    return sec.to_s unless sec.nil? || sec.to_s.strip.empty?

    nil
  end

  def resolve_subsection(fm, rel_path, pictures_mode)
    return "notes" if pictures_mode

    raw = explicit_subsection_value(fm)
    if raw
      normalized = raw.strip.downcase.gsub(/\s+/, " ")
      mapped = SUBSECTION_ALIASES[normalized]
      return mapped if mapped && mapped != "pictures"

      warn "Warning: Unrecognized subsection/section '#{raw.strip}' in #{rel_path}; falling back to 'notes' (_notes/)."
      return "notes"
    end

    lower_rel = rel_path.downcase
    if lower_rel.start_with?("content/blog/")
      "blogs"
    elsif lower_rel.start_with?("maths/")
      "math"
    elsif lower_rel.start_with?("book reviews/", "clippings/")
      "reading"
    elsif lower_rel.start_with?("content/fiction/", "content/logs/")
      "unfinished"
    else
      "notes"
    end
  end

  def resolve_title(fm, body, stem)
    fm_title = fm["title"]
    return fm_title.to_s.strip if fm_title.is_a?(String) && !fm_title.strip.empty?
    return fm_title.to_s unless fm_title.nil? || fm_title.to_s.strip.empty?

    in_fence = false
    fence_char = nil
    fence_len = 0
    body.each_line do |line|
      stripped = line.lstrip
      if !in_fence && (m = stripped.match(/\A(`{3,}|~{3,})/))
        in_fence = true
        fence_char = m[1][0]
        fence_len = m[1].length
        next
      elsif in_fence
        if stripped.match?(/\A#{Regexp.escape(fence_char)}{#{fence_len},}\s*\z/)
          in_fence = false
        end
        next
      end

      if (h = line.match(/\A#\s+(.+?)\s*\z/))
        heading = h[1].sub(/\s+#+\s*\z/, "").strip
        return heading unless heading.empty?
      end
    end

    stem
  end

  def normalize_title_for_compare(str)
    str.to_s.strip.gsub(/\s+/, " ").downcase
  end

  def strip_matching_leading_h1(body, title)
    lines = body.lines
    idx = 0
    idx += 1 while idx < lines.size && lines[idx].strip.empty?
    return body if idx >= lines.size

    if (m = lines[idx].match(/\A#\s+(.+?)\s*\z/))
      heading = m[1].sub(/\s+#+\s*\z/, "").strip
      if normalize_title_for_compare(heading) == normalize_title_for_compare(title)
        idx += 1
        idx += 1 while idx < lines.size && lines[idx].strip.empty?
        return lines[idx..].join
      end
    end

    body
  end

  def prose_after_stripping_embeds(body)
    cleaned = body.gsub(/!\[\[[^\[\]\n]+?\]\]/, "")
    cleaned.strip
  end

  def slugify(text)
    slug = text.to_s.downcase
               .gsub(/[^a-z0-9]+/, "-")
               .gsub(/^-+|-+$/, "")
    slug
  end

  def short_hash(text)
    Digest::SHA1.hexdigest(text.to_s)[0, 6]
  end

  def assign_note_slug(stem, rel_path, collection_dir, used_note_targets, prev_files)
    base = slugify(stem)
    base = "note-#{short_hash(rel_path)}" if base.empty?

    candidate = base
    rel_candidate = File.join(collection_dir, "#{candidate}.md")

    # Avoid overwriting pre-existing non-manifest repo files
    if non_manifest_exists?(rel_candidate, prev_files)
      candidate = "vault-#{candidate}"
      rel_candidate = File.join(collection_dir, "#{candidate}.md")
    end

    # Avoid collisions across synced notes in the same run (or secondary non-manifest collision)
    if used_note_targets.include?(rel_candidate) || non_manifest_exists?(rel_candidate, prev_files)
      candidate = "#{candidate}-#{short_hash(rel_path)}"
      rel_candidate = File.join(collection_dir, "#{candidate}.md")
    end

    # Guaranteed uniqueness even in pathological hash collision
    counter = 2
    while used_note_targets.include?(rel_candidate) || non_manifest_exists?(rel_candidate, prev_files)
      candidate_try = "#{candidate}-#{counter}"
      rel_candidate = File.join(collection_dir, "#{candidate_try}.md")
      counter += 1
    end

    used_note_targets.add(rel_candidate)
    File.basename(rel_candidate, ".md")
  end

  def non_manifest_exists?(repo_rel, prev_files)
    abs = File.join(@repo_root, repo_rel)
    File.exist?(abs) && !prev_files.include?(repo_rel)
  end

  def build_link_index(planned_notes)
    by_rel_stem = {}
    by_stem = {}

    planned_notes.each do |n|
      next unless n[:emit_md] && n[:url]

      by_rel_stem[n[:rel_stem].downcase] = n[:url]
      by_stem[n[:stem].downcase] ||= n[:url]
    end

    { by_rel_stem: by_rel_stem, by_stem: by_stem }
  end

  def transform_body(body, pictures_mode:, asset_index:, link_index:, used_asset_targets:, prev_files:)
    protected_tokens = []
    nonce = generate_nonce(body)

    # 1. Protect fenced code blocks and inline code spans
    text = protect_code(body, protected_tokens, nonce)

    # 2. Rewrite attachment embeds ![[...]]
    copied_assets = []
    text = text.gsub(/!\[\[([^\[\]\n]+?)\]\]/) do
      inner = Regexp.last_match(1)
      rewrite_embed(
        inner,
        pictures_mode: pictures_mode,
        asset_index: asset_index,
        used_asset_targets: used_asset_targets,
        prev_files: prev_files,
        copied_assets: copied_assets
      )
    end

    # 3. Rewrite internal wikilinks [[...]] (ignoring [[2]](url) citations)
    text = text.gsub(/\[\[([^\[\]\n]+?)\]\](?!\()/) do
      inner = Regexp.last_match(1)
      rewrite_wikilink(inner, link_index)
    end

    # 4. Normalize Obsidian callouts (> [!NOTE] Title)
    text = text.gsub(/^([ \t]*>[ \t]*)\[!([A-Za-z0-9_-]+)\][+-]?[ \t]*(.*)$/) do
      prefix = Regexp.last_match(1)
      kind = Regexp.last_match(2).upcase
      rest = Regexp.last_match(3).strip
      rest.empty? ? "#{prefix}**[#{kind}]**" : "#{prefix}**[#{kind}]** #{rest}"
    end

    # 5. Protect existing math blocks ($$...$$, \[...\], \(...\)) and normalize single $...$
    text, has_math = process_math(text, protected_tokens, nonce)

    # 6. Restore all protected segments
    text = restore_protected(text, protected_tokens, nonce)

    [text, has_math, copied_assets]
  end

  def generate_nonce(text)
    nonce = "PROT"
    nonce += "X" while text.include?("@@#{nonce}_")
    nonce
  end

  def store_protected(val, store, nonce)
    idx = store.length
    store << val
    "@@#{nonce}_#{idx}@@"
  end

  def protect_code(text, store, nonce)
    # Process line by line to handle fenced code blocks cleanly, then inline code spans on non-fenced chunks
    out = +""
    buffer = +""
    lines = text.lines
    i = 0

    while i < lines.length
      line = lines[i]
      if (m = line.match(/\A([ \t]*)(`{3,}|~{3,})(.*)\n?\z/))
        unless buffer.empty?
          out << protect_inline_code(buffer, store, nonce)
          buffer.clear
        end

        fence_char = m[2][0]
        fence_len = m[2].length
        fence_block = +line
        i += 1
        while i < lines.length
          fence_block << lines[i]
          if lines[i].match?(/\A[ \t]*#{Regexp.escape(fence_char)}{#{fence_len},}[ \t]*\n?\z/)
            i += 1
            break
          end
          i += 1
        end
        out << store_protected(fence_block, store, nonce)
      else
        buffer << line
        i += 1
      end
    end

    out << protect_inline_code(buffer, store, nonce) unless buffer.empty?
    out
  end

  def protect_inline_code(text, store, nonce)
    # CommonMark-style backtick span matching: N backticks matched by exact N backticks
    result = +""
    pos = 0
    len = text.length

    while pos < len
      bt_idx = text.index("`", pos)
      if bt_idx.nil?
        result << text[pos..]
        break
      end

      # Ignore escaped backtick \`
      if bt_idx > 0 && text[bt_idx - 1] == "\\"
        result << text[pos..bt_idx]
        pos = bt_idx + 1
        next
      end

      result << text[pos...bt_idx]
      tick_end = bt_idx
      tick_end += 1 while tick_end < len && text[tick_end] == "`"
      tick_count = tick_end - bt_idx
      opener = "`" * tick_count

      # Search for matching exact backtick run (not part of longer run)
      search_pos = tick_end
      close_idx = nil
      while (cand = text.index(opener, search_pos))
        after_cand = cand + tick_count
        before_ok = cand == tick_end || text[cand - 1] != "`"
        after_ok = after_cand >= len || text[after_cand] != "`"
        if before_ok && after_ok
          close_idx = cand
          break
        end
        # Skip past the entire backtick run
        search_pos = after_cand
        search_pos += 1 while search_pos < len && text[search_pos] == "`"
      end

      if close_idx
        span = text[bt_idx...(close_idx + tick_count)]
        result << store_protected(span, store, nonce)
        pos = close_idx + tick_count
      else
        result << opener
        pos = tick_end
      end
    end

    result
  end

  def rewrite_embed(inner, pictures_mode:, asset_index:, used_asset_targets:, prev_files:, copied_assets:)
    parts = inner.split("|").map(&:strip)
    raw_target = parts[0].to_s
    # Strip #heading or #^blockid if present
    target_path = raw_target.split("#", 2).first.to_s.strip
    return "[attachment: #{inner}]" if target_path.empty?

    alt_parts = parts[1..].reject { |p| p.empty? || p.match?(/\A\d+(?:\s*x\s*\d+)?\z/i) }
    fallback_stem = File.basename(target_path, File.extname(target_path))
    alt = alt_parts.empty? ? fallback_stem : alt_parts.join(" ")
    alt = alt.gsub("[", "\\[").gsub("]", "\\]")

    found = find_vault_asset(target_path, asset_index)
    if found && IMAGE_EXTENSIONS.include?(found[:ext])
      dest_dir = pictures_mode ? "assets/pictures" : "assets/obsidian"
      dest_rel = assign_asset_dest(found, dest_dir, used_asset_targets, prev_files)
      copied_assets << [dest_rel, found[:abs]]
      "![#{alt}](/#{dest_rel})"
    else
      "[attachment: #{File.basename(target_path)}]"
    end
  end

  def find_vault_asset(target_path, asset_index)
    normalized = target_path.tr("\\", "/").sub(%r{\A/+}, "").downcase
    asset_index[:by_rel][normalized] || asset_index[:by_basename][File.basename(normalized)]
  end

  def assign_asset_dest(found, dest_dir, used_asset_targets, prev_files)
    @assigned_assets ||= {}
    cache_key = [dest_dir, found[:rel]]
    return @assigned_assets[cache_key] if @assigned_assets.key?(cache_key)

    @asset_source_map ||= {}
    safe_stem = slugify(found[:stem])
    safe_stem = "asset-#{short_hash(found[:rel])}" if safe_stem.empty?
    ext = found[:ext]

    candidate_name = "#{safe_stem}#{ext}"
    dest_rel = File.join(dest_dir, candidate_name)

    if non_manifest_exists?(dest_rel, prev_files)
      candidate_name = "vault-#{safe_stem}#{ext}"
      dest_rel = File.join(dest_dir, candidate_name)
    end

    if (used_asset_targets.include?(dest_rel) && @asset_source_map[dest_rel] != found[:rel]) ||
       non_manifest_exists?(dest_rel, prev_files)
      candidate_name = "#{File.basename(candidate_name, ext)}-#{short_hash(found[:rel])}#{ext}"
      dest_rel = File.join(dest_dir, candidate_name)
    end

    used_asset_targets.add(dest_rel)
    @asset_source_map[dest_rel] = found[:rel]
    @assigned_assets[cache_key] = dest_rel
    dest_rel
  end

  def rewrite_wikilink(inner, link_index)
    target_part, label_part = inner.split("|", 2)
    note_ref, anchor = target_part.to_s.split("#", 2)
    note_ref = note_ref.to_s.strip.tr("\\", "/").sub(%r{\A/+}, "").sub(/\.md\z/i, "")
    anchor_str = anchor.to_s.strip

    display = if label_part && !label_part.strip.empty?
                label_part.strip
              elsif !note_ref.empty?
                File.basename(note_ref)
              else
                anchor_str
              end

    return display if note_ref.empty?

    key = note_ref.downcase
    url = link_index[:by_rel_stem][key] || link_index[:by_stem][File.basename(key)]
    if url
      full_url = anchor_str.empty? ? url : "#{url}##{slugify(anchor_str)}"
      "[#{display}](#{full_url})"
    else
      display
    end
  end

  def process_math(text, store, nonce)
    has_math = false

    # Protect existing $$...$$, \[...\], \(...\) so single-dollar scanner won't touch them,
    # while normalizing pipe characters inside math so Kramdown GFM tables are never triggered.
    protected_text = text.gsub(/\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\(([^\n]+?)\\\)/) do
      has_math = true
      m = Regexp.last_match
      normalized = if m[1]
                     "$$#{normalize_math_pipes(m[1])}$$"
                   elsif m[2]
                     "\\[#{normalize_math_pipes(m[2])}\\]"
                   else
                     "\\(#{normalize_math_pipes(m[3])}\\)"
                   end
      store_protected(normalized, store, nonce)
    end

    # Scan single-line inline $...$ and normalize to $$...$$
    out_lines = protected_text.lines.map do |line|
      converted_line, line_has_math = convert_inline_dollars(line)
      has_math ||= line_has_math
      converted_line
    end

    [out_lines.join, has_math]
  end

  def normalize_math_pipes(expr)
    expr.gsub(/(\\*)\|\|?/) do |match|
      slashes = Regexp.last_match(1)
      pipes = match[slashes.length..]
      after_pos = Regexp.last_match.end(0)
      next_char = expr[after_pos]
      spacer = next_char && next_char.match?(/[A-Za-z0-9]/) ? " " : ""

      if slashes.length.odd?
        # Escaped \| (preserving any preceding \\ pairs) -> \Vert
        "#{slashes[0...-1]}\\Vert#{spacer}#{pipes.length > 1 ? "\\vert#{spacer}" : ""}"
      elsif pipes.length == 2
        # Unescaped || -> \Vert
        "#{slashes}\\Vert#{spacer}"
      else
        # Unescaped | -> \vert
        "#{slashes}\\vert#{spacer}"
      end
    end
  end

  def convert_inline_dollars(line)
    has_math = false
    out = +""
    pos = 0
    len = line.length

    while pos < len
      idx = line.index("$", pos)
      if idx.nil?
        out << line[pos..]
        break
      end

      # Escaped \$ or part of $$
      if (idx > 0 && line[idx - 1] == "\\") || (idx + 1 < len && line[idx + 1] == "$")
        out << line[pos..idx]
        pos = idx + 1
        next
      end

      # Opening $ cannot be followed by whitespace or newline
      if idx + 1 >= len || line[idx + 1].match?(/\s/)
        out << line[pos..idx]
        pos = idx + 1
        next
      end

      # Find matching closing $ on the same line
      close_idx = find_closing_dollar(line, idx + 1)
      if close_idx
        expr = line[(idx + 1)...close_idx]
        if valid_inline_math_expr?(expr)
          out << line[pos...idx]
          out << "$$#{normalize_math_pipes(expr)}$$"
          has_math = true
          pos = close_idx + 1
          next
        end
      end

      out << line[pos..idx]
      pos = idx + 1
    end

    [out, has_math]
  end

  def find_closing_dollar(line, start_pos)
    pos = start_pos
    len = line.length

    while pos < len
      idx = line.index("$", pos)
      return nil if idx.nil?

      # Skip escaped \$
      if idx > 0 && line[idx - 1] == "\\"
        pos = idx + 1
        next
      end

      # Skip $$
      if idx + 1 < len && line[idx + 1] == "$"
        pos = idx + 2
        next
      end

      # Closing $ cannot be preceded by whitespace, cannot be followed by a digit (currency guard like $50-$100)
      prev_char = line[idx - 1]
      next_char = idx + 1 < len ? line[idx + 1] : nil
      if !prev_char.match?(/\s/) && (next_char.nil? || !next_char.match?(/\d/))
        return idx
      end

      pos = idx + 1
    end

    nil
  end

  def valid_inline_math_expr?(expr)
    return false if expr.empty? || expr.include?("\n")
    # Inline math cannot contain an unescaped '$'
    return false if expr.match?(/(?<!\\)\$/)

    # Guard against prose accidentally spanning between currency amounts
    if expr.match?(/\A\d/) && expr.match?(/\s/)
      return true if expr.match?(/[\\^_{}=<>+*\/|]/)
      return true if expr.match?(/\A(?:\d{1,2}|[A-Za-z])(?:\s*,\s*(?:\d{1,2}|[A-Za-z]))+\z/)
      return true if expr.include?("-") && !expr.match?(/[a-zA-Z]{3,}/)

      return false
    end

    true
  end

  def restore_protected(text, store, nonce)
    text.gsub(/@@#{Regexp.escape(nonce)}_(\d+)@@/) do
      store[Regexp.last_match(1).to_i]
    end
  end

  def resolve_date(fm, abs_path)
    [fm["date"], fm["published"], fm["created"]].each do |candidate|
      next if candidate.nil?

      parsed = coerce_date(candidate)
      return parsed if parsed
    end

    File.mtime(abs_path).to_date
  end

  def coerce_date(val)
    return val if val.is_a?(Date) && !val.is_a?(DateTime)
    return val.to_date if val.respond_to?(:to_date)

    str = val.to_s.strip.gsub(/\A\[\[|\]\]\z/, "")
    return nil if str.empty?

    Date.parse(str)
  rescue ArgumentError
    nil
  end

  def build_output_frontmatter(fm, title:, abs_path:, has_math:)
    out = {
      "layout" => "entry",
      "title" => title,
      "date" => resolve_date(fm, abs_path)
    }

    if fm["description"].is_a?(String) && !fm["description"].strip.empty?
      out["description"] = fm["description"].strip
    end

    if fm["tags"].is_a?(Array)
      tags = fm["tags"].map { |t| t.to_s.strip }.reject(&:empty?)
      out["tags"] = tags unless tags.empty?
    elsif fm["tags"].is_a?(String) && !fm["tags"].strip.empty?
      tags = fm["tags"].split(",").map(&:strip).reject(&:empty?)
      out["tags"] = tags unless tags.empty?
    end

    out["math"] = true if has_math
    out
  end

  def serialize_note(frontmatter, body)
    yaml_str = YAML.dump(frontmatter)
    yaml_str = "#{yaml_str}\n" unless yaml_str.end_with?("\n")
    clean_body = body.sub(/\A\n+/, "")
    clean_body = "#{clean_body}\n" unless clean_body.empty? || clean_body.end_with?("\n")
    "#{yaml_str}---\n\n#{clean_body}"
  end

  def apply_or_report(desired_files, prev_files, total_flagged, excluded_count)
    to_add = []
    to_update = []
    unchanged = []

    desired_files.keys.sort.each do |rel|
      abs = File.join(@repo_root, rel)
      if !File.exist?(abs)
        to_add << rel
      elsif File.binread(abs) != desired_files[rel].b
        to_update << rel
      else
        unchanged << rel
      end
    end

    to_remove = prev_files.to_a.sort.select do |rel|
      !desired_files.key?(rel) && File.exist?(File.join(@repo_root, rel))
    end

    if @dry_run
      puts "[dry-run] Vault: #{@vault_root}"
      puts "[dry-run] Repo:  #{@repo_root}"
      puts "[dry-run] Flagged notes: #{total_flagged}, Excluded notes: #{excluded_count}"
      puts "[dry-run] Planned additions (#{to_add.size}):"
      to_add.each { |f| puts "  + #{f}" }
      puts "[dry-run] Planned updates (#{to_update.size}):"
      to_update.each { |f| puts "  ~ #{f}" }
      puts "[dry-run] Planned removals (#{to_remove.size}):"
      to_remove.each { |f| puts "  - #{f}" }
      puts "[dry-run] Unchanged (#{unchanged.size})"
      return
    end

    to_add.each do |rel|
      abs = File.join(@repo_root, rel)
      FileUtils.mkdir_p(File.dirname(abs))
      File.binwrite(abs, desired_files[rel])
      puts "  + #{rel}" if @verbose
    end

    to_update.each do |rel|
      abs = File.join(@repo_root, rel)
      FileUtils.mkdir_p(File.dirname(abs))
      File.binwrite(abs, desired_files[rel])
      puts "  ~ #{rel}" if @verbose
    end

    to_remove.each do |rel|
      abs = File.join(@repo_root, rel)
      FileUtils.rm_f(abs)
      puts "  - #{rel}" if @verbose
    end

    manifest_data = {
      "version" => 1,
      "vault" => @vault_root,
      "generated_at" => Time.now.utc.iso8601,
      "files" => desired_files.keys.sort
    }
    File.write(@manifest_path, "#{JSON.pretty_generate(manifest_data)}\n", encoding: "utf-8")

    puts "Obsidian sync complete: #{total_flagged} flagged, #{excluded_count} excluded | +#{to_add.size} ~#{to_update.size} -#{to_remove.size} (=#{unchanged.size} unchanged)"
  end
end

if $PROGRAM_NAME == __FILE__
  default_repo = if File.exist?(File.join(Dir.pwd, "_config.yml"))
                   Dir.pwd
                 else
                   File.expand_path("..", __dir__)
                 end

  options = {
    vault: DEFAULT_VAULT,
    repo: default_repo,
    dry_run: false,
    verbose: false
  }

  parser = OptionParser.new do |opts|
    opts.banner = "Usage: ruby scripts/sync_obsidian.rb [options]"
    opts.on("--vault PATH", "Path to Obsidian vault (read-only; default: #{DEFAULT_VAULT})") do |v|
      options[:vault] = v
    end
    opts.on("--repo PATH", "Path to Jekyll repo root (default: #{default_repo})") do |r|
      options[:repo] = r
    end
    opts.on("--dry-run", "Show planned changes without writing any files") do
      options[:dry_run] = true
    end
    opts.on("-v", "--verbose", "Print detailed file operations") do
      options[:verbose] = true
    end
    opts.on("-h", "--help", "Show this help message") do
      puts opts
      exit 0
    end
  end

  begin
    parser.parse!(ARGV)
  rescue OptionParser::InvalidOption, OptionParser::MissingArgument => e
    warn e.message
    warn parser
    exit 1
  end

  ObsidianSyncer.new(options).run
end
