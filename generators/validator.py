from datetime import date
import sys
import traceback
from typing import Annotated, Any, Self, Union

from pydantic import BaseModel, BeforeValidator, ConfigDict, HttpUrl, ModelWrapValidatorHandler, TypeAdapter, ValidationError, model_validator
import yaml
import glob

class SkillTree(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tree: Tree
    sections: list[Sections] | None = None
    items: list[Item]
    
class Tree(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    name: str
    kind: str
    parent_trees: list[str] | None = None
    requires: list[str] | None = None
    authored_by: list[AuthoredBy]
    created_at: date
    updated_at: date
    badge: Tree_Badge | None = None
    next: Tree_Next | None = None
    description: str
    branches: list[Tree_Branches] | None = None
    
class Tree_Badge(BaseModel):
    name: str
    description: str
    
class Tree_Next(BaseModel):
    tree: str | None = None
    text: str
    
class AuthoredBy(BaseModel):
    name: str
    github: str
    
class Tree_Branches(BaseModel):
    id: str
    name: str
    
class Sections(BaseModel):
    id: str
    name: str

class Item_Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    tier: int | None = None
    branch: str | None = None
    track: str | None = None
    name: str
    description: str | None = None
    section: str | None = None
    roles: Role | list[str | Role]
    side_quest: bool | None = None
    required: bool | None = None
    actor: str | None = None
    kind: str
    runs: int | None = None
    pass_score: int | None = None
    target: int | None = None
    requires: list[str | dict[str, int]] | None = None
    supervision: str | None = None
    parts: list[Item_Parts] | None = None
    verify: Verify_anyOf
    notes: str | None = None
    training: list[Item_Training] | None = None
    practical: Item_Practical | None = None
    bonus: list[Item_Bonus] | None = None
    renews: str | dict[str, int]
    visibility: str
    authored_by: list[AuthoredBy] | None = None
    status: str | None = None
    part_of_hybrid: str | None = None
    related: list[str] | None = None
    
class Item_Ref(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ref: str
    section: str | None = None
    tier: int | None = None
    
class Item_Parts(BaseModel):
    id: str
    name: str
    by: dict[str, list[Verify_anyOf_Entry] | Verify_anyOf_Entry | str]
    
class Item_Training(BaseModel):
    type: str
    label: str
    url: HttpUrl | None = None
    
class Item_Practical(BaseModel):
    summary: str
    steps: list[str]
    
class Item_Bonus(BaseModel):
    label: str
    url: HttpUrl
    
class Role(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str
    when: str
    
class Verify_anyOf(BaseModel):
    model_config = ConfigDict(extra="forbid")
    method: str
    claim: bool | None = None
    by: dict[str, list[Verify_anyOf_Entry] | Verify_anyOf_Entry | str] | None = None
    source: Verify_Source | None = None
    
class Verify_Source(BaseModel):
    tab: str | None = None
    tabs: list[str] | None = None
    where: str | None = None
    version_prefix: str | None = None
    
    @model_validator(mode='after')
    def check_fields(self):
        if self.tab is None and self.tabs is None:
            raise ValueError('Either tab field or tabs field must be provided')
        return self

class Verify_anyOf_Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str
    tree: str | None = None
    
def route_skillTree_entry(value):
    if "id" in value:
        return Item_Entry.model_validate(value)
    return Item_Ref.model_validate(value)
    
Item = Annotated[Item_Entry | Item_Ref, BeforeValidator(route_skillTree_entry)]

def validate_yaml(): 
    success = True 
    for file in glob.glob('content/raptacon/trees/*.yml', recursive=True):
        entries = yaml.safe_load(open(file))
        print(f"validating '{file}'...")
        try:
            SkillTree(**entries)
        except ValidationError as e:
            traceback.print_exception(e, colorize=True)
            success = False
    if not success:
        sys.exit(1)
    
    print('all yaml valid')

if __name__ == "__main__":
    validate_yaml()