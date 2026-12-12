from datetime import date
import sys
import traceback
from typing import Annotated, Any, Self, TypedDict, Union

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, HttpUrl, ModelWrapValidatorHandler, TypeAdapter, ValidationError, ValidationInfo, field_validator, model_validator
import yaml
import glob

class SkillTree(BaseModel):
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
    name: str
    description: str | None = None
    section: str | None = None
    roles: list[str | RoleConditional]
    kind: str
    target: int | None = None
    track: str | None = None
    verify: Verify_anyOf
    renews: str | TypedDict("StrictDict", {"months": int}) # type: ignore
    visibility: str
    requires: list[str | TypedDict("StrictDict", {"hours": int})] | None = None # type: ignore
    required: bool | None = None
    status: str | None = None
    training: list[Item_Training] | None = None
    bonus: list[Item_Bonus] | None = None
    practical: Item_Practical | None = None
    authored_by: list[AuthoredBy] | None = None
    created_at: date | None = None  # note: definition of created_at or 
    updated_at: date | None = None  # updated_at overrides tree-level definition


    tier: int | None = Field(default=None, validate_default=True)
    # branch: str | None = None
    # side_quest: bool | None = None
    # actor: str | None = None
    # runs: int | None = None
    # pass_score: int | None = None
    # supervision: str | None = None
    # parts: list[Item_Parts] | None = None
    # notes: str | None = None
    # part_of_hybrid: str | None = None
    # related: list[str] | None = None
    
    @field_validator("tier")
    @classmethod
    def validate_tier_from_filename(cls, v, info):
        if info.context is None:
            current = None
        else:
            current = info.context.get("filepath")
        if current in ["content/raptacon/trees/networking.yml", "content/raptacon/trees/design.yml", "content/raptacon/trees/electronics.yml", 
                       "content/raptacon/trees/leds.yml", "content/raptacon/trees/manufacturing.yml", "content/raptacon/trees/marketing.yml", 
                       "content/raptacon/trees/outreach.yml", "content/raptacon/trees/programming.yml", "content/raptacon/trees/strategy.yml"]: # trees where 'tier' is used instead of 'section'
            if v is None:
                raise ValueError("field 'tier' is required")
        else:
            if v is not None:
                raise ValueError("extra field 'tier' is not permitted in this tree - use field 'section' instead")
        return v
    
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
    roles: list[str] | None = None
    
class Item_Practical(BaseModel):
    summary: str
    steps: list[str]
    
class Item_Bonus(BaseModel):
    label: str
    url: HttpUrl
    
class RoleConditional(BaseModel):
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
    
def route_skillTree_entry(value, info):
    if "id" in value:
        return Item_Entry.model_validate(value, context=info.context)
    return Item_Ref.model_validate(value, context=info.context)
    
Item = Annotated[Item_Entry | Item_Ref, BeforeValidator(route_skillTree_entry)]

def validate_yaml(): 
    success = True 
    for file in glob.glob('content/raptacon/trees/*.yml', recursive=True):
        entries = yaml.safe_load(open(file))
        print(f"validating '{file}'...")
        try:
            SkillTree.model_validate(entries, context={"filepath": file})
        except ValidationError as e:
            traceback.print_exception(e, colorize=True)
            success = False
    if not success:
        sys.exit(1)
    
    print('all yaml valid')

if __name__ == "__main__":
    validate_yaml()