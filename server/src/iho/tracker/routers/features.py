"""GET /api/features: a tela "O que dá para fazer" (/recursos), o catalogo de recursos do InHouseOS para quem
olha (iho.features, LAB-428): o que e novo, o que a pessoa ja usa, o que ainda nao usa e o que ja mostraram
para ela, quando e por onde. So a propria pessoa, nunca outra. Ver a tela conta como mostrado (canal tela)."""
from fastapi import APIRouter, Depends, HTTPException, Request, status

from iho.tracker.auth import Identity, current_identity

router = APIRouter()


@router.get("/api/features")
def get_features(request: Request, ident: Identity = Depends(current_identity)) -> dict:
    catalog = getattr(request.app.state, "features", None)
    if catalog is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "catalogo de recursos indisponivel")
    return catalog(ident.email)
