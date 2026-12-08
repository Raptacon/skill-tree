from datetime import date
from typing import Annotated, Any, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, HttpUrl, ModelWrapValidatorHandler, ValidationError, model_validator
import yaml
import glob

class SkillTree(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tree: Tree
    items: list[Item]
    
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
    
class Item_Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    tier: int
    name: str
    description: str
    section: str | None = None
    roles: Role | list[str]
    kind: str
    requires: list[str] | None = None
    parts: list[Item_Parts] | None = None
    renews: str
    verify: Verify_anyOf
    training: list[Item_Training] | None = None
    bonus: list[Item_Bonus] | None = None
    renews: str
    visibility: str
    
class Item_Ref(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ref: str
    tier: int | None = None
    
class Item_Parts(BaseModel):
    id: str
    name: str
    by: dict[str, list[Verify_anyOf_Entry] | Verify_anyOf_Entry | str]
    
class Item_Training(BaseModel):
    type: str
    label: str
    url: HttpUrl
    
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
    by: dict[str, list[Verify_anyOf_Entry] | Verify_anyOf_Entry | str] | None = None

class Verify_anyOf_Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str
    tree: str
    
def route_skillTree_entry(value):
    if "id" in value:
        return Item_Entry.model_validate(value)
    return Item_Ref.model_validate(value)
    
Item = Annotated[Item_Entry | Item_Ref, BeforeValidator(route_skillTree_entry)]

def validate_yaml():  
    for file in glob.glob('content/raptacon/trees/*.yml', recursive=True):
        entries = yaml.safe_load(open(file))
        print(f"validating '{file}'...")
        SkillTree(**entries)
        
    print('all yaml valid')

if __name__ == "__main__":
    validate_yaml()