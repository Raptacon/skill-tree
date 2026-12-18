from datetime import date
from pathlib import Path
import sys
import traceback
from typing import Annotated, Any, Self, TypedDict, Union

from pydantic import BaseModel, BeforeValidator, ConfigDict, EmailStr, Field, HttpUrl, ModelWrapValidatorHandler, TypeAdapter, ValidationError, ValidationInfo, field_validator, model_validator
from pydantic_extra_types.phone_numbers import PhoneNumber, PhoneNumberValidator
import yaml
import glob
import common


VALID_ROLES = [valid_role["id"] for valid_role in common.load_roles().get("member_roles")]
VALID_ROLE_CONDITIONALS = [valid_role["id"] for valid_role in common.load_roles().get("conditions")]
VALID_SIGNOFF_ROLES = [valid_role["id"] for valid_role in common.load_roles().get("signoff_roles")]

class SkillTree(BaseModel):
    tree: Tree
    sections: list[Sections] | None = None
    items: list[Item]
    
    @model_validator(mode="before")
    @classmethod
    def add_to_all_items(cls, data, info):
        if info.context.get("second_pass"):
            return data
        items = data["items"]
        for item in items:
            if "id" in item:
                all_items[item["id"]] = item.copy()
                all_items[item["id"]].pop("id")
                all_items[item["id"]]["location"] = info.context.get("filename")
        return data
    
    @model_validator(mode="before")
    @classmethod
    def verify_no_personal_information(cls, data, info):
        if info.context.get("second_pass"):
            return data
        for value in data["tree"].values():
            if isinstance(value, dict):
                for item in value.values():
                    try:
                        TypeAdapter(EmailStr).validate_python(item)
                    except ValidationError:
                        # not an email
                        pass
                    else:
                        raise ValueError(f"'{item}' is an email - people data goes in the roster, not the repo")
                    try:
                        TypeAdapter(PhoneNumberValidator(default_region="US")).validate_python(item)
                    except ValidationError:
                        # not a phone number
                        pass
                    else:
                        raise ValueError(f"'{item}' is a phone number - people data goes in the roster, not the repo")
                    try:
                        TypeAdapter(Annotated[int, Field(gt=1000000, lt=99999999)]).validate_python(item)
                    except ValidationError:
                        # not an 8 digit number (school id)
                        pass
                    else:
                        raise ValueError(f"'{item}' is a possible school district ID - people data goes in the roster, not the repo")
            elif isinstance(value, list):
                for item in value:
                    try:
                        TypeAdapter(EmailStr).validate_python(item)
                    except ValidationError:
                        # not an email
                        pass
                    else:
                        raise ValueError(f"'{item}' is an email - people data goes in the roster, not the repo")
                    try:
                        TypeAdapter(PhoneNumberValidator(default_region="US")).validate_python(item)
                    except ValidationError:
                        # not a phone number
                        pass
                    else:
                        raise ValueError(f"'{item}' is a phone number - people data goes in the roster, not the repo")
                    try:
                        TypeAdapter(Annotated[int, Field(gt=1000000, lt=99999999)]).validate_python(item)
                    except ValidationError:
                        # not an 8 digit number (school id)
                        pass
                    else:
                        raise ValueError(f"'{item}' is a possible school district ID - people data goes in the roster, not the repo")
            else:
                try:
                    TypeAdapter(EmailStr).validate_python(value)
                except ValidationError:
                    # not an email
                    pass
                else:
                    raise ValueError(f"'{value}' is an email - people data goes in the roster, not the repo")
                try:
                    TypeAdapter(PhoneNumberValidator(default_region="US")).validate_python(value)
                except ValidationError:
                    # not a phone number
                    pass
                else:
                    raise ValueError(f"'{value}' is a phone number - people data goes in the roster, not the repo")
                try:
                    TypeAdapter(Annotated[int, Field(gt=1000000, lt=99999999)]).validate_python(value)
                except ValidationError:
                    # not an 8 digit number (school id)
                    pass
                else:
                    raise ValueError(f"'{item}' is a possible school district ID - people data goes in the roster, not the repo")
        return data
        
    
    @model_validator(mode="after")
    def resolve_section(self, info: ValidationInfo):
        if self.sections is None or info.context.get("second_pass"):
            return self
        id_sections = []
        for section in self.sections:
            id_sections.append(section.id)
            
        for item in self.items:
            if isinstance(item, Item_Ref):
                continue
            if item.section not in id_sections:
                raise ValueError(f"section '{item.section}' does not exist")
        return self
    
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
    model_config = ConfigDict(extra="forbid")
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


    tier: int | None = None
    branch: str | None = None
    side_quest: bool | None = None
    actor: str | None = None
    runs: int | None = None
    pass_score: int | None = None
    supervision: str | None = None
    parts: list[Item_Parts] | None = None
    notes: str | None = None
    part_of_hybrid: str | None = None
    related: list[str] | None = None
    
    @field_validator("id")
    @classmethod
    def validate_unique_ids(cls, v, info):
        if info.context.get("second_pass"):
            return v
        already_exists = v in all_ids
        all_items[v]["location"] = info.context.get("filename")
        if already_exists is True:
            raise ValueError(f"ids must be unique - id already exists in {all_items[v]["location"]}")
        all_ids.append(v)
        return v
    
    @field_validator("requires")
    @classmethod
    def validate_requires(cls, v, info):
        if not info.context.get("second_pass"):
            return v
        for requirement in v:
            if isinstance(requirement, dict):
                continue
            exists = all_items.get(requirement, None)
            if exists is None:
                raise ValueError(f"given requirement does not exist as an id")
        cycling_requirements = validate_requirements(v)
        if cycling_requirements is not None:
            raise ValueError(f"requirement '{cycling_requirements}' cannot have cycles")
        return v
    
    @field_validator("roles")
    @classmethod
    def validate_roles(cls, v, info):
        if info.context.get("second_pass"):
            return v
        for role in v:
            if isinstance(role, str):
                if role not in VALID_ROLES:
                    raise ValueError(f"role '{role}' does not exist")
            else:
                if role.role not in VALID_ROLES:
                    raise ValueError(f"role '{role.role}' does not exist")
                if role.when not in VALID_ROLE_CONDITIONALS:
                    raise ValueError(f"conditional '{role.when}' does not exist")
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
    
    @field_validator("by")
    @classmethod
    def validate_signoff_source(cls, v, info):
        if info.context.get("second_pass"):
            return v
        if v.get("any_of", None) is None:
            return v
        for role in v["any_of"]:
            if isinstance(role, str):
                if role not in VALID_SIGNOFF_ROLES:
                    raise ValueError(f"signoff role '{role}' does not exist")
            elif isinstance(role, Verify_anyOf_Entry):
                if role.role not in VALID_SIGNOFF_ROLES:
                    raise ValueError(f"signoff role '{role.role}' does not exist")
            else:
                for entry in role:
                    if entry.role not in VALID_SIGNOFF_ROLES:
                        raise ValueError(f"signoff role '{entry.role}' does not exist")
        return v
    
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
all_items = {}
all_ids = []

def validate_requirements(requirements):
    if requirements is None:
        return None
    for requirement in requirements:
        if not isinstance(requirement, str):
            return None
        required_item = all_items[requirement]
        item_requirement = required_item.get("requires", None)
        try:
            if validate_requirements(item_requirement) is not None:
                return requirement
        except RecursionError:
            return requirement
    
    
def validate_yaml(): 
    success = True 
    for file in glob.glob('content/raptacon/trees/*.yml', recursive=True):
        entries = yaml.safe_load(open(file))
        filename = Path(file).name
        print(f"validating '{file}'...")
        try:
            SkillTree.model_validate(entries, context={"filename": filename, "second_pass": False})
        except ValidationError as e:
            validation_error = ValidationError.from_exception_data(
                title=filename,
                line_errors=e.errors()
            )
            traceback.print_exception(validation_error, colorize=True)
            success = False
            
    # validation occurs twice because we need to know ids before we can resolve the requires field
    # this is also why we filter out other validation errors except for resolve requires errors
    print("resolving requirements...")
    for file in glob.glob('content/raptacon/trees/*.yml', recursive=True):
        entries = yaml.safe_load(open(file))
        filename = Path(file).name
        try:
            SkillTree.model_validate(entries, context={"filename": filename, "second_pass": True})
        except ValidationError as e:
            errors = [error for error in e.errors() if error["loc"][-1] == "requires"]
            if errors:
                validation_error = ValidationError.from_exception_data(
                    title=filename,
                    line_errors=errors,
                )
                traceback.print_exception(validation_error, colorize=True)
                success = False
    if not success:
        sys.exit(1)
    
    print('all yaml valid')

if __name__ == "__main__":
    validate_yaml()