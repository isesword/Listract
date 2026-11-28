package listextract

import (
	"strings"
	"unicode"
	"unicode/utf8"

	"github.com/antchfx/htmlquery"
	"golang.org/x/net/html"
)

// Document wraps the parsed HTML tree. Only this file touches the DOM library;
// the rest of the package uses the small helper API below.
type Document struct {
	Root *html.Node
}

func ParseHTML(raw string) (*Document, error) {
	root, err := htmlquery.Parse(strings.NewReader(raw))
	if err != nil {
		return nil, err
	}
	return &Document{Root: root}, nil
}

func q(top *html.Node, expr string) []*html.Node {
	out, err := htmlquery.QueryAll(top, expr)
	if err != nil {
		return nil
	}
	return out
}

func q1(top *html.Node, expr string) *html.Node {
	out, err := htmlquery.Query(top, expr)
	if err != nil {
		return nil
	}
	return out
}

func attr(n *html.Node, key string) string {
	for _, a := range n.Attr {
		if strings.EqualFold(a.Key, key) {
			return a.Val
		}
	}
	return ""
}

func hasAttr(n *html.Node, key string) bool {
	for _, a := range n.Attr {
		if strings.EqualFold(a.Key, key) {
			return true
		}
	}
	return false
}

func tag(n *html.Node) string {
	if n == nil || n.Type != html.ElementNode {
		return ""
	}
	return strings.ToLower(n.Data)
}

func class(n *html.Node) string { return attr(n, "class") }
func id(n *html.Node) string    { return attr(n, "id") }

func children(n *html.Node) []*html.Node {
	var out []*html.Node
	for c := n.FirstChild; c != nil; c = c.NextSibling {
		if c.Type == html.ElementNode {
			out = append(out, c)
		}
	}
	return out
}

func parent(n *html.Node) *html.Node { return n.Parent }

func prevElement(n *html.Node) *html.Node {
	for p := n.PrevSibling; p != nil; p = p.PrevSibling {
		if p.Type == html.ElementNode {
			return p
		}
	}
	return nil
}

func nextElement(n *html.Node) *html.Node {
	for p := n.NextSibling; p != nil; p = p.NextSibling {
		if p.Type == html.ElementNode {
			return p
		}
	}
	return nil
}

func ancestors(n *html.Node) []*html.Node {
	var out []*html.Node
	for p := n.Parent; p != nil && p.Type == html.ElementNode; p = p.Parent {
		out = append(out, p)
	}
	return out
}

// textContent mirrors lxml's text_content(): concatenate all descendant text
// nodes, including tails, without inserting separators.
func textContent(n *html.Node) string {
	var b strings.Builder
	var walk func(*html.Node)
	walk = func(x *html.Node) {
		if x.Type == html.TextNode {
			b.WriteString(x.Data)
		}
		for c := x.FirstChild; c != nil; c = c.NextSibling {
			walk(c)
		}
	}
	walk(n)
	return b.String()
}

func innerText(n *html.Node) string { return textContent(n) }

func normText(s string) string {
	return strings.TrimSpace(collapseSpace(s))
}

func collapseSpace(s string) string {
	var b strings.Builder
	space := false
	for _, r := range s {
		if unicode.IsSpace(r) {
			if !space {
				b.WriteByte(' ')
				space = true
			}
			continue
		}
		b.WriteRune(r)
		space = false
	}
	return b.String()
}

func textLen(s string) int {
	var b strings.Builder
	for _, r := range s {
		if !unicode.IsSpace(r) {
			b.WriteRune(r)
		}
	}
	return utf8.RuneCountInString(b.String())
}

func runeLen(s string) int { return utf8.RuneCountInString(s) }

func removeNode(n *html.Node) {
	if n == nil || n.Parent == nil {
		return
	}
	n.Parent.RemoveChild(n)
}

func elementSiblings(n *html.Node) []*html.Node {
	if n.Parent == nil {
		return nil
	}
	return children(n.Parent)
}

func sameNode(a, b *html.Node) bool { return a == b }

func containsNode(anc, n *html.Node) bool {
	if anc == nil || n == nil {
		return false
	}
	for cur := n; cur != nil; cur = cur.Parent {
		if cur == anc {
			return true
		}
	}
	return false
}

func xpathPath(n *html.Node) string {
	var parts []string
	for cur := n; cur != nil && cur.Type == html.ElementNode; cur = cur.Parent {
		t := tag(cur)
		idx := 1
		count := 0
		if cur.Parent != nil {
			for s := cur.Parent.FirstChild; s != nil; s = s.NextSibling {
				if s.Type == html.ElementNode && tag(s) == t {
					count++
					if s == cur {
						idx = count
					}
				}
			}
		}
		seg := t
		if count > 1 {
			seg += "[" + itoa(idx) + "]"
		}
		parts = append([]string{seg}, parts...)
	}
	return "/" + strings.Join(parts, "/")
}

func itoa(n int) string {
	if n == 0 {
		return "0"
	}
	s := ""
	for n > 0 {
		s = string(rune('0'+n%10)) + s
		n /= 10
	}
	return s
}
