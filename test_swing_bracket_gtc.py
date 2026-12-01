"""Regression check: future swing PAPER bracket orders must use GTC."""
import ast
from pathlib import Path
def test_swing_bracket_duration():
    tree=ast.parse(Path(__file__).with_name("alpaca_paper.py").read_text())
    candidates=[]
    for node in ast.walk(tree):
        if not isinstance(node,ast.Dict):continue
        pairs={}
        for key,val in zip(node.keys,node.values):
            if isinstance(key,ast.Constant) and isinstance(key.value,str):
                pairs[key.value]=val
        cls=pairs.get("order_class")
        if isinstance(cls,ast.Constant) and cls.value=="bracket":
            candidates.append(pairs)
    assert candidates,"Swing bracket order payload not found"
    for item in candidates:
        tif=item.get("time_in_force")
        assert isinstance(tif,ast.Constant) and tif.value=="gtc", "Swing bracket order must be GTC"
if __name__=="__main__":
    test_swing_bracket_duration()
    print("PASS: future PAPER swing bracket orders use GTC")
