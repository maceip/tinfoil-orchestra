// Set the cover and contents, with live type in the exported PDF.
#let book = json(bytes(sys.inputs.at("book")))
#let ink = rgb("#172632")
#let accent = rgb(book.color)
#let paper = rgb("#fff9ea")
#let roman = ("Baskerville", "Libertinus Serif")
#let display = ("Bodoni 72", "Baskerville", "Libertinus Serif")
#let sans = ("IBM Plex Sans", "Helvetica Neue", "Libertinus Sans")
#set page(width: 600pt, height: 800pt, margin: 0pt, fill: paper)
#set text(font: roman, fill: ink)
#set par(leading: 0pt)
#let small(body, size: 12pt) = text(font: sans, size: size, tracking: 2pt, weight: "semibold", body)
#let rule(y) = place(top + center, dy: y, line(length: 518pt, stroke: 0.8pt + accent))
#let imprint() = {
  place(top + left, dx: 41pt, dy: 35pt, text(font: sans, size: 15pt, tracking: 0.3pt, weight: "bold")[llm.express])
  place(top + right, dx: -41pt, dy: 35pt, text(fill: accent,small[VOLUME #book.number]))
  rule(57pt)
}
#imprint()
#place(top + center, dy: 74pt, text(font: display, size: 76pt, tracking: -1.6pt, book.title.at(0)))
#place(top + center, dy: 154pt, text(font: display, style: "italic", fill: accent, size: 74pt, tracking: -1.5pt, book.title.at(1)))
#place(top + center, dy: 238pt, image("plates/" + book.art + ".png", width: 518pt, height: 417pt, fit: "cover"))
#place(top + center, dy: 685pt, text(size: 21pt, style: "italic", book.subtitle))
#rule(735pt)
#place(top + center, dy: 752pt, text(fill: accent,small(size: 11pt)[RESEARCH  #h(6pt) • #h(6pt)  llm.express  #h(6pt) • #h(6pt)  2026]))
#for entries in book.contents.chunks(book.rows) [
#pagebreak()
#imprint()
#place(top + left, dx: 41pt, dy: 85pt, text(font: display, size: 53pt, tracking: -1pt)[Contents])
#for (i, entry) in entries.enumerate() {
  let y = (159 + 72 * i) * 1pt
  rule(y)
  place(top + left, dx: 41pt, dy: y + 11pt, text(fill: accent, small(size: 9pt,upper(entry.kind))))
  place(top + left, dx: 41pt, dy: y + 27pt, block(width: 465pt, {
    set par(leading: 5pt)
    text(size: 18pt, entry.title)
  }))
  place(top + right, dx: -41pt, dy: y + 26pt, text(size: 20pt, fill: accent, style: "italic",str(entry.page)))
}
#rule(735pt)
#place(top + left, dx: 41pt, dy: 750pt, text(size: 14pt, style: "italic", book.title.join(" ")))
#place(top + right, dx: -41pt, dy: 752pt, small(size: 10pt)[CONTENTS])
]
