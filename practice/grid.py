"""Shared snap-to-cell battlefield coordinates, independent of display pixels."""
GRID_COLS=8
GRID_ROWS=256

def valid_cell(x,y):
    if type(x) is not int or type(y) is not int or not (0<=x<GRID_COLS and 0<=y<GRID_ROWS):
        raise ValueError("Posizione di griglia non valida.")
    return x,y

def position(piece):return piece.grid_x,piece.grid_y

def free_cell(items,preferred=None,exclude=()):
    if preferred is not None:valid_cell(*preferred)
    ignored=set(exclude)
    occupied={position(p) for p in items if p.uid not in ignored}
    cells=((x,y) for y in range(GRID_ROWS) for x in range(GRID_COLS))
    if preferred is None:
        cell=next((c for c in cells if c not in occupied),None)
    else:
        px,py=preferred
        cell=min((c for c in cells if c not in occupied),key=lambda c:(abs(c[0]-px)+abs(c[1]-py),abs(c[1]-py),c[1],c[0]),default=None)
    if cell is None:raise ValueError("Campo di battaglia pieno.")
    return cell

def identity(piece):
    # Oracle ID is the same across printings. Compact cards use id=oracle_id.
    # Tokens also include type/PT/text so unrelated custom tokens never merge.
    c=piece.card
    if piece.token:return ("token",piece.name.casefold(),c.get("type"),c.get("pt"),c.get("oracle"),c.get("colors"))
    return ("card",c.get("oracle_id") or c.get("id") or piece.name.casefold())
