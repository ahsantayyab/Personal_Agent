"""Memory API: the Memory page lists, edits, deletes and exports what Alexa remembers."""

import json

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.memory import service
from app.modules.memory.models import Memory
from app.modules.memory.schemas import MemoryCreate, MemoryOut, MemoryUpdate

router = APIRouter(prefix="/memories", tags=["memory"])


def _get_or_404(db: Session, memory_id: int) -> Memory:
    memory = db.get(Memory, memory_id)
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory not found")
    return memory


@router.get("", response_model=list[MemoryOut])
def list_memories(
    db: Session = Depends(get_db),
    category: str | None = None,
    q: str | None = Query(default=None, max_length=200),
):
    return service.list_memories(db, category=category, query=q)


@router.get("/export")
def export_memories(db: Session = Depends(get_db)) -> Response:
    data = [MemoryOut.model_validate(m).model_dump(mode="json") for m in service.list_memories(db)]
    return Response(
        json.dumps(data, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="alexa-memories.json"'},
    )


@router.post("", response_model=MemoryOut, status_code=201)
def create_memory(body: MemoryCreate, db: Session = Depends(get_db)):
    memory = service.create_memory(db, body.content, body.category, body.sensitive, source="manual")
    db.commit()
    return memory


@router.patch("/{memory_id}", response_model=MemoryOut)
def update_memory(memory_id: int, body: MemoryUpdate, db: Session = Depends(get_db)):
    memory = service.update_memory(db, _get_or_404(db, memory_id), body.model_dump(exclude_unset=True))
    db.commit()
    return memory


@router.delete("/{memory_id}", status_code=204)
def delete_memory(memory_id: int, db: Session = Depends(get_db)) -> Response:
    db.delete(_get_or_404(db, memory_id))
    db.commit()
    return Response(status_code=204)
