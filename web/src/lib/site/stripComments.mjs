// Vite plugin: removes HTML comments from markdown sources before Astro renders them.
// The policy drafts in docs/store/ carry REVIEW and TO CONFIRM notes as comments; they
// stay out of the site, including the HTML source.

export function stripMarkdownComments(source) {
  return source
    .replace(/^[ \t]*<!--[\s\S]*?-->[ \t]*\r?\n/gm, '') // comment lines
    .replace(/[ \t]*<!--[\s\S]*?-->/g, ''); // comments inside a line
}

export default function stripComments() {
  return {
    name: 'strip-markdown-comments',
    enforce: 'pre',
    transform(code, id) {
      if (!id.split('?')[0].endsWith('.md')) return null;
      return { code: stripMarkdownComments(code), map: null };
    },
  };
}
