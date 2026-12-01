import sys; from relief import *
out = sys.argv[1]
LEDGER = ["#######.","########","##....##","########","#######.","######..","#######.","########","##....##","########","#######."]
marks = {
 "logo":  [(LEDGER, "green", 0, 0)],
}
words = {
 "logo":  "blue blue blue lblue lblue green green green",
}
for k, m in marks.items():
    open(f"{out}/{k}-mark.svg","w").write(svg(m))
    pw, _ = word("CADTOBOM", words[k].split())
    open(f"{out}/{k}-wordmark.svg","w").write(svg(pw))
    # horizontal lockup: mark scaled to word height (4 units)
    mh = max(oy + len(r)*S for r,_,_,oy,*_ in m); sc = 4.0 / mh
    lk = [(r, p, ox*sc, oy*sc, sc) for r, p, ox, oy, *_ in m]
    mw = max(ox*sc + len(r[0])*S*sc for r,_,ox,_,*_ in m) + D*sc
    pw, _ = word("CADTOBOM", words[k].split(), ox=mw + 1.4)
    open(f"{out}/{k}-lockup.svg","w").write(svg(lk + pw))
