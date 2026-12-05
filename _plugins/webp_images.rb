# frozen_string_literal: true

# Serves converted WebP twins for legacy images at build time.
#
# scripts/webp-convert.mjs (CI, runs before `jekyll build`) writes a
# same-name .webp twin for every PNG/JPEG under assets/images. This plugin
# then rewrites rendered HTML so visitors download the twin instead of the
# original:
#
#   <img ... src="/assets/images/foo.png" ...>
#     ->
#   <picture>
#     <source type="image/webp" srcset="/assets/images/foo.webp">
#     <img ... src="/assets/images/foo.png" ...>
#   </picture>
#
# Only local asset paths under /assets/images are touched, and only when the
# twin actually exists, so external images and any missing twin keep serving
# the original file.

module Jekyll
  class WebpImages
    LEGACY_SRC = %r{(/assets/images/[^"'\s>]+?)\.(png|jpe?g)(?=["'\s>])}i.freeze

    IGNORED_TAGS = %w(script style pre code).freeze

    def initialize(site)
      @site = site
      @twins = collect_twins
      Jekyll.logger.info "webp_images:", "#{@twins.size} WebP twin(s) available"
    end

    def process!
      return if @twins.empty?

      count = 0
      @site.pages.each do |page|          # docs, landing pages, integration pages
        count += rewrite_document(page)
      end
      @site.posts.docs.each do |post|     # blog articles
        count += rewrite_document(post)
      end
      Jekyll.logger.info "webp_images:", "rewrote #{count} <img> tag(s)"
    end

    private

    def collect_twins
      twins = {}
      base = File.join(@site.source, "assets", "images")
      Dir.glob(File.join(base, "**", "*.webp")).each do |twin_path|
        rel = twin_path.delete_prefix(base).delete_prefix("/")
        twins["/assets/images/#{rel}"] = true
      end
      twins
    end
    # nothing special: Site#process hooks below

    def rewrite_document(doc)
      output = doc.output
      return 0 unless output.include?("<img")

      changed = 0
      doc.output = output.gsub(/<img\b[^>]*>/im) do |tag|
        src = tag.scan(/src=("|')(.*?)\1/).dig(0, 1)
        next tag if src.nil?

        match = src.match(LEGACY_SRC)
        next tag if match.nil?

        webp_src = "#{match[1]}.webp"
        next tag unless @twins.key?(webp_src)

        changed += 1
        "<picture><source type=\"image/webp\" srcset=\"#{webp_src}\">#{tag}</picture>"
      end
      changed
    end
  end
end

Jekyll::Hooks.register :site, :post_read do |site|
  # Twins are written to the source tree by scripts/webp-convert.mjs before the
  # build starts, so the site's static file list (which includes assets/images)
  # is already final here; rewrite rendered output later in the build.
  converter = Jekyll::WebpImages.new(site)

  Jekyll::Hooks.register :site, :post_render do |rendered_site|
    converter.process!
  end
end
