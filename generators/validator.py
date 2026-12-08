from datetime import date
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, ModelWrapValidatorHandler, ValidationError, model_validator
import yaml
import glob

class SkillTree(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tree: Tree
    items: list[ItemRef | ItemEntry]
    
class Tree(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    name: str
    kind: str
    parent_trees: list[str] | None = None
    requires: list[str] | None = None
    authored_by: list[dict[str, str]]
    created_at: date
    updated_at: date
    description: str
    
class ItemEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    name: str
    description: str
    section: str | None = None
    roles: Role
    kind: str
    requires: dict[str, int]
    renews: str
    verify: Verify_anyOf
    renews: str
    visibility: str
    
class ItemRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tier: int | None = None
    
class Role(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str
    when: str
    
class Verify_anyOf(BaseModel):
    model_config = ConfigDict(extra="forbid")
    method: str
    by: dict[str, Verify_anyOf_Entry]

class Verify_anyOf_Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str
    tree: str
    
def validate_yaml():
    for file in glob.glob('content/raptacon/trees/*.yml', recursive=True):
        entries = yaml.safe_load(open(file))
        print(f"validating '{file}'...")
        SkillTree(**entries)
        
    print('all yaml valid')

if __name__ == "__main__":
    validate_yaml()