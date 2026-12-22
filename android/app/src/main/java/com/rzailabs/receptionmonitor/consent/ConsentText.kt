package com.rzailabs.receptionmonitor.consent

/** One block of a consent or policy text, as the screen lays it out. */
sealed interface TextBlock {
    data class Title(val text: String) : TextBlock
    data class Heading(val text: String) : TextBlock
    data class Paragraph(val text: String) : TextBlock
    data class Bullet(val text: String) : TextBlock
}

/**
 * A versioned text from docs/store (W31): front matter with the version, then simple
 * markdown. The consent checkbox line ("- [ ] ...") becomes [checkboxLabel]; the button
 * line ("[Continue]  [Privacy policy]") is dropped, since the screen draws its own buttons.
 */
data class ConsentText(
    val version: Int,
    val lang: String,
    val blocks: List<TextBlock>,
    val checkboxLabel: String?,
) {
    companion object {
        private val comment = Regex("<!--.*?-->", RegexOption.DOT_MATCHES_ALL)
        private val buttonLine = Regex("^\\[[^]]+](\\s+\\[[^]]+])*$")

        /** Parses the file. Throws IllegalArgumentException when the front matter is missing. */
        fun parse(source: String, versionKey: String = "consent_version"): ConsentText {
            val lines = source.replace("\r\n", "\n").lines()
            require(lines.firstOrNull()?.trim() == "---") { "no front matter" }
            val end = lines.drop(1).indexOfFirst { it.trim() == "---" } + 1
            require(end > 0) { "front matter not closed" }
            val meta = lines.subList(1, end).mapNotNull { line ->
                val i = line.indexOf(':')
                if (i < 0) null else line.substring(0, i).trim() to line.substring(i + 1).trim()
            }.toMap()
            val version = requireNotNull(meta[versionKey]?.toIntOrNull()) { "no $versionKey" }
            val body = lines.drop(end + 1).joinToString("\n").replace(comment, "")
            val blocks = mutableListOf<TextBlock>()
            var checkbox: String? = null
            for (raw in body.lines()) {
                val line = raw.trim()
                when {
                    line.isEmpty() -> Unit
                    line.startsWith("- [ ]") -> checkbox = line.removePrefix("- [ ]").trim()
                    line.startsWith("## ") -> blocks += TextBlock.Heading(line.removePrefix("## ").trim())
                    line.startsWith("# ") -> blocks += TextBlock.Title(line.removePrefix("# ").trim())
                    line.startsWith("- ") -> blocks += TextBlock.Bullet(line.removePrefix("- ").trim())
                    buttonLine.matches(line) -> Unit
                    else -> blocks += TextBlock.Paragraph(line)
                }
            }
            return ConsentText(version, meta["lang"].orEmpty(), blocks, checkbox)
        }
    }
}
