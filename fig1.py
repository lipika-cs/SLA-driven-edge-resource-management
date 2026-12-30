"""Fig. 1 architecture: one left-to-right flow, grayscale. Writes fig1_architecture.drawio
(editable in draw.io) and fig1_architecture.pdf/png rendered from the same geometry."""
import html
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

# id: (x, y, w, h, label, fill)
B = {
 "load":  (10, 95, 95, 60, "Client\nrequests\n(load λ(t))", "#FFFFFF"),
 "svc":   (140, 80, 135, 90, "Request chain\n5 services, replicas\nunder CPU limit L", "#FFFFFF"),
 "exp":   (310, 95, 100, 60, "Exporters\n(node, kubelet)\nS series", "#F2F2F2"),
 "prom":  (445, 95, 105, 60, "Prometheus\nscrape every D s", "#F2F2F2"),
 "ana":   (585, 95, 115, 60, "Analytics\nre-fits A series\n(window H or incr.)", "#F2F2F2"),
 "hpa":   (735, 95, 105, 60, "Autoscaler\n(HPA rule,\nevery D s)", "#FFFFFF"),
 "rule":  (445, 10, 395, 42, "Headroom rule (Algorithm 1)\nsets D from C, a_p, τ₀, SLA target, S_p, A_p", "#FFFFFF"),
 "cpu":   (140, 205, 700, 34, "C shared CPU cores: services + m(D, S, A) monitoring and analytics", "#D9D9D9"),
}
# (src, dst, style, label)
E = [("load", "svc", "solid", ""), ("svc", "exp", "solid", ""), ("exp", "prom", "solid", ""),
     ("prom", "ana", "solid", ""), ("ana", "hpa", "solid", ""),
     ("rule", "prom", "dashed", "D"), ("rule", "ana", "dashed", "")]
W, H = 850, 250

def drawio():
    cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
    for k, (x, y, w, h, lab, fill) in B.items():
        st = f"rounded=1;whiteSpace=wrap;html=1;fillColor={fill};strokeColor=#000000;fontColor=#000000;fontFamily=Times New Roman;fontSize=11;arcSize=8;"
        cells.append(f'<mxCell id="{k}" value="{html.escape(lab).replace(chr(10), "&lt;br&gt;")}" style="{st}" vertex="1" parent="1"><mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
    for i, (s, d, sty, lab) in enumerate(E):
        st = "endArrow=block;endFill=1;html=1;strokeColor=#000000;fontFamily=Times New Roman;fontSize=10;" + ("dashed=1;" if sty == "dashed" else "")
        cells.append(f'<mxCell id="e{i}" value="{lab}" style="{st}" edge="1" parent="1" source="{s}" target="{d}"><mxGeometry relative="1" as="geometry"/></mxCell>')
    # feedback: autoscaler -> services (scale replicas), routed under the boxes
    st = "endArrow=block;endFill=1;html=1;strokeColor=#000000;dashed=1;edgeStyle=orthogonalEdgeStyle;fontFamily=Times New Roman;fontSize=10;exitX=0.5;exitY=1;entryX=0.5;entryY=1;"
    cells.append(f'<mxCell id="fb" value="scale replicas" style="{st}" edge="1" parent="1" source="hpa" target="svc"><mxGeometry relative="1" as="geometry"><Array as="points"><mxPoint x="787" y="188"/><mxPoint x="207" y="188"/></Array></mxGeometry></mxCell>')
    xml = (f'<mxfile host="app.diagrams.net"><diagram name="Fig1"><mxGraphModel dx="{W}" dy="{H}" grid="0" page="0">'
           f'<root>{"".join(cells)}</root></mxGraphModel></diagram></mxfile>')
    open("fig1_architecture.drawio", "w").write(xml)

def render():
    fig, ax = plt.subplots(figsize=(7.16, 7.16 * H / W))
    ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.axis("off")
    for k, (x, y, w, h, lab, fill) in B.items():
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=4", fc=fill, ec="black", lw=0.7))
        ax.text(x + w / 2, y + h / 2, lab, ha="center", va="center", fontsize=6.6, family="serif")
    def c(k, side):
        x, y, w, h = B[k][:4]
        return {"r": (x + w, y + h / 2), "l": (x, y + h / 2), "b": (x + w / 2, y + h), "t": (x + w / 2, y)}[side]
    for s, d, sty, lab in E:
        if s == "rule":
            p0 = (c(d, "t")[0], B["rule"][1] + B["rule"][3]); p1 = c(d, "t")
        else:
            p0, p1 = c(s, "r"), c(d, "l")
        ax.annotate("", p1, p0, arrowprops=dict(arrowstyle="-|>", lw=0.7, color="black", ls="--" if sty == "dashed" else "-", mutation_scale=7))
        if lab:
            ax.text((p0[0] + p1[0]) / 2 + (6 if s == "rule" else 0), (p0[1] + p1[1]) / 2 - (0 if s == "rule" else 6), lab,
                    ha="left" if s == "rule" else "center", va="center" if s == "rule" else "bottom", fontsize=6, family="serif", style="italic")
    yb = 186
    ax.plot([c("hpa", "b")[0]] * 2, [c("hpa", "b")[1], yb], "k--", lw=0.7)
    ax.plot([c("hpa", "b")[0], c("svc", "b")[0]], [yb, yb], "k--", lw=0.7)
    ax.annotate("", c("svc", "b"), (c("svc", "b")[0], yb), arrowprops=dict(arrowstyle="-|>", lw=0.7, color="black", ls="--", mutation_scale=7))
    ax.text(500, yb - 2, "scale replicas", ha="center", va="bottom", fontsize=6, family="serif", style="italic")
    fig.tight_layout(pad=0.1)
    for ext in ("pdf", "png"):
        fig.savefig(f"../figs/fig1_architecture.{ext}", dpi=300)

drawio(); render()
