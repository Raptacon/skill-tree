#!/usr/bin/env python3
"""Validates skill tree definitions; Checks all models against a predefined
schema and reports any fields which don't match. Only trees defined in
content/<team>/trees/<tree>.yml are audited - and roles.yml determines
whether inputted roles within the skill tree are valid.

In addition to the required schema, the validator also:
    - Checks for unique item ids across all tree files
    - Resolves references created by the `section`, `roles`, `requires`, and
    `verify.by` fields as well as `when:` conditionals
    - Ensures that the references created by `requires` does not loop
    - lints for personal data such as emails, phone numbers and school IDs

"""

from datetime import date
from pathlib import Path
import sys
import traceback
from typing import Annotated, TypedDict

from pydantic import BaseModel, BeforeValidator, ConfigDict, EmailStr, Field, HttpUrl, ModelWrapValidatorHandler, TypeAdapter, ValidationError, ValidationInfo, field_validator, model_validator
from pydantic_core import InitErrorDetails
from pydantic_extra_types.phone_numbers import PhoneNumberValidator
import yaml
import glob
import common


VALID_MEMBER_ROLES = [valid_role["id"] for valid_role in common.load_roles().get("member_roles")]
VALID_ROLE_CONDITIONALS = [valid_role["id"] for valid_role in common.load_roles().get("conditions")]
VALID_SIGNOFF_ROLES = [valid_role["id"] for valid_role in common.load_roles().get("signoff_roles")]


class SkillTree(BaseModel):
    """
    Payload representing the root skill tree; contains the contents of the
    entire .yml file it validates.
    """

    model_config = ConfigDict(extra="forbid")
    tree: Tree
    sections: list[Sections] | None = None
    items: list[Item]

    @model_validator(mode="before")
    @classmethod
    def add_to_all_items(cls, data: dict, info: ValidationInfo) -> dict:
        """Adds all fields to the global `all_items` dict for requirements & unique id verifications"""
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
    def verify_no_personal_information(cls, data: dict, info: ValidationInfo) -> dict:
        """Lints the model in it's entirety for people data - if any is found, a `ValueError` is raised"""
        if not info.context.get("second_pass"):
            lint_fields(data)
        return data

    @model_validator(mode="wrap")
    @classmethod
    def show_item_id(cls, data: dict, handler: ModelWrapValidatorHandler):
        """Shows the id of an item within the printed traceback should validation of that item fail"""
        try:
            return handler(data)
        except ValidationError as e:
            items = data.get("items", [])
            new_errors = []
            for err in e.errors():
                location = list(err["loc"])
                if location[0] == "items":
                    idx = location[1]
                    location[1] = items[idx].get("id", idx)
                new_errors.append(InitErrorDetails(type=err["type"], loc=location, input=err["input"], ctx=err.get("ctx", {})))
            raise ValidationError.from_exception_data(title=e.title, line_errors=new_errors)

    @model_validator(mode="after")
    def resolve_section(self, info: ValidationInfo):
        """Verifies that values in the `section` field are valid - otherwise a `ValueError` is raised"""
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
    """
    Payload representing the `tree` field in the SkillTree model; contains
    metadata about the skill tree it represents
    """

    model_config = ConfigDict(extra="forbid")
    id: str
    name: str
    kind: str
    parent_trees: list[str] | None = None
    requires: list[str] | None = None
    tier_hours: dict[int, int] | None = None
    authored_by: list[AuthoredBy]
    created_at: date
    updated_at: date
    badge: Tree_Badge | None = None
    next: Tree_Next | None = None
    description: str
    branches: list[Tree_Branches] | None = None


class Tree_Badge(BaseModel):
    """
    Payload representing the `badge` field in a SkillTree's `tree` field;
    contains information about the badge it represents
    """

    model_config = ConfigDict(extra="forbid")
    name: str
    description: str


class Tree_Next(BaseModel):
    """
    Payload representing the `next` field in a SkillTree's `tree` field;
    contains information about the 'next' skill tree it represents
    """

    model_config = ConfigDict(extra="forbid")
    tree: str | None = None
    text: str


class AuthoredBy(BaseModel):
    """
    Payload representing the `authored_by` field in either a SkillTree's
    `tree` field or among an item entry within a SkillTree's `item` field;
    contains information about the authors of the tree/item it represents
    """

    model_config = ConfigDict(extra="forbid")
    name: str | None = None    # adults only; students are credited by GitHub username
    github: str | None = None

    @model_validator(mode="after")
    def check_someone(self):
        if not self.name and not self.github:
            raise ValueError("an author needs a github username (or, for an adult, a name)")
        return self


class Tree_Branches(BaseModel):
    """
    Payload representing the `branches` field in a SkillTree's `tree` field;
    contains information about the branching trees which it represents
    """

    model_config = ConfigDict(extra="forbid")
    id: str
    name: str


class Sections(BaseModel):
    """
    Payload representing the `sections` field in the SkillTree model;
    contains information of a section in the skill tree it represents
    """

    model_config = ConfigDict(extra="forbid")
    id: str
    name: str


class Item_Entry(BaseModel):
    """
    Payload representing the `items` field in the SkillTree model;
    contains information of every item in the skill tree it represents
    """
    model_config = ConfigDict(extra="forbid")
    id: str
    name: str
    safety: bool | None = None
    description: str | None = None
    section: str | None = None
    roles: list[str | Item_RoleConditional]
    kind: str
    target: int | None = None
    track: str | None = None
    verify: Item_Verify
    renews: str | TypedDict("StrictDict", {"months": int})  # type: ignore
    visibility: str
    requires: list[str | TypedDict("StrictDict", {"hours": int})] | None = None  # type: ignore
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
    def validate_unique_ids(cls, v: str, info: ValidationInfo) -> str:
        """Verify that all item ids are unique - a `ValueError` is raised if one isn't"""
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
    def validate_requires(cls, v: list[str | dict] | None, info: ValidationInfo) -> list[str | dict] | None:
        """Verify that all items required by the item currently being validated
        are valid -  A `ValueError` is raised if the id refrenced by a
        requirement does not exist, or if they create cycles."""
        if not info.context.get("second_pass"):
            return v
        for requirement in v:
            if isinstance(requirement, dict):
                continue
            exists = all_items.get(requirement, None)
            if exists is None:
                raise ValueError("given requirement does not exist as an id")
        cycling_requirements = get_cycling_requirements(v)
        if cycling_requirements is not None:
            raise ValueError(f"requirement '{cycling_requirements}' cannot have cycles")
        return v

    @field_validator("roles")
    @classmethod
    def validate_roles(cls, v: str, info: ValidationInfo) -> str:
        """Verify member roles and role conditionals exist - A `ValueError`
        is raised if a member role or role conditional does not exist"""
        if info.context.get("second_pass"):
            return v
        for role in v:
            if isinstance(role, str):
                if role not in VALID_MEMBER_ROLES:
                    raise ValueError(f"role '{role}' does not exist")
            else:
                if role.role not in VALID_MEMBER_ROLES:
                    raise ValueError(f"role '{role.role}' does not exist")
                if role.when not in VALID_ROLE_CONDITIONALS:
                    raise ValueError(f"conditional '{role.when}' does not exist")
        return v


class Item_Ref(BaseModel):
    """
    Payload representing possible references to other trees in a SkillTree's
    `items` field; contains information about the tree it represents
    """

    model_config = ConfigDict(extra="forbid")
    ref: str
    section: str | None = None
    tier: int | None = None


class Item_Parts(BaseModel):
    """
    Payload representing a possible `parts` field in a SkillTree's item entry;
    contains information about the parts of the entry it represents.
    """

    model_config = ConfigDict(extra="forbid")
    id: str
    name: str
    by: dict[str, list[Item_Verify_anyOf] | Item_Verify_anyOf | str]


class Item_Training(BaseModel):
    """
    Payload representing a possible `training` field in a SkillTree's item
    entry; contains information about training for the entry it represents
    """

    model_config = ConfigDict(extra="forbid")
    type: str
    label: str
    url: HttpUrl | None = None
    roles: list[str] | None = None


class Item_Practical(BaseModel):
    """
    Payload representing a possible `practical` field in a SkillTree's item
    entry; contains information about a practical for the entry it represents
    """

    model_config = ConfigDict(extra="forbid")
    summary: str
    steps: list[str]


class Item_Bonus(BaseModel):
    """
    Payload representing possible `bonus` fields in a SkillTree's item
    entry; contains information about bonuses for the entry it represents
    """

    model_config = ConfigDict(extra="forbid")
    label: str
    url: HttpUrl


class Item_RoleConditional(BaseModel):
    """
    Payload representing additional roles and their `when` fields for the
    `roles` field in a SkillTree's item entry; contains information about
    roles and when they are applicable for the entry it represents.
    """

    model_config = ConfigDict(extra="forbid")
    role: str
    when: str


class Item_Verify(BaseModel):
    """
    Payload representing the `verify` field in a SkillTree's item entry;
    contains information about verification for the entry it represents.
    """

    model_config = ConfigDict(extra="forbid")
    method: str
    claim: bool | None = None
    by: dict[str, list[Item_Verify_anyOf] | Item_Verify_anyOf | str] | None = None
    source: Item_Verify_Source | None = None

    @field_validator("by")
    @classmethod
    def validate_signoff_source(cls, v, info: ValidationInfo) -> dict[str, list[Item_Verify_anyOf] | Item_Verify_anyOf | str] | None:
        """Ensures that the provided signoff source exists in roles.yml"""
        if info.context.get("second_pass"):
            return v
        if v.get("any_of", None) is None:
            return v
        for role in v["any_of"]:
            if isinstance(role, str):
                if role not in VALID_SIGNOFF_ROLES:
                    raise ValueError(f"signoff role '{role}' does not exist")
            elif isinstance(role, Item_Verify_anyOf):
                if role.role not in VALID_SIGNOFF_ROLES:
                    raise ValueError(f"signoff role '{role.role}' does not exist")
            else:
                for entry in role:
                    if entry.role not in VALID_SIGNOFF_ROLES:
                        raise ValueError(f"signoff role '{entry.role}' does not exist")
        return v


class Item_Verify_Source(BaseModel):
    """
    Payload representing the `source` field in a SkillTree's item entry should
    it be provided in the entry's `verify` field; contains information about
    verification for the entry it represents.
    """

    model_config = ConfigDict(extra="forbid")
    tab: str | None = None
    tabs: list[str] | None = None
    where: str | None = None
    version_prefix: str | None = None
    columns: list[str] | None = None
    sum: str | None = None
    scope: str | None = None

    @model_validator(mode='after')
    def check_fields(self):
        """Verifies if `tab` or `tabs` is provided - a `ValueError` is raised if neither are"""
        if self.tab is None and self.tabs is None:
            raise ValueError('either tab field or tabs field must be provided')
        return self


class Item_Verify_anyOf(BaseModel):
    """Payload representing an entry in `Item_Verify`'s `by` field within a
    SkillTree's item entry should the `by` field be provided` field;
    contains information about verification for the entry it represents.
    """

    model_config = ConfigDict(extra="forbid")
    role: str
    tree: str | None = None


def route_skillTree_entry(value: dict, info: ValidationInfo) -> Item_Entry | Item_Ref:
    """Returns the best model to validate against based off provided value

    Args:
        value (dict): The value to validate
        info (ValidationInfo): Validation information to pass on

    Returns:
        Item_Entry | Item_Ref: The best model to validate against
    """

    if "id" in value:
        return Item_Entry.model_validate(value, context=info.context)
    return Item_Ref.model_validate(value, context=info.context)


Item = Annotated[Item_Entry | Item_Ref, BeforeValidator(route_skillTree_entry)]
all_items = {}
all_ids = []


def lint_fields(field: dict | list | str):
    """Recursively checks the provided field for personal data

    People data goes in the roster, not the repo. If any is detected
    (emails, phone numbers or 8-digit numbers like school IDs), a
    `ValueError` is raised.

    Args:
        field (dict | list | str): The field to lint

    Raises:
        ValueError: If an email is detected
        ValueError: If a phone number is detected
        ValueError: If an 8-digit number (School ID) is detected
    """

    if isinstance(field, str):
        try:
            TypeAdapter(EmailStr).validate_python(field)
        except ValidationError:
            # not an email
            pass
        else:
            raise ValueError(f"'{field}' is an email - people data goes in the roster, not the repo")
        try:
            TypeAdapter(PhoneNumberValidator(default_region="US")).validate_python(field)
        except ValidationError:
            # not a phone number
            pass
        else:
            raise ValueError(f"'{field}' is a phone number - people data goes in the roster, not the repo")
        try:
            TypeAdapter(Annotated[int, Field(gt=1000000, lt=99999999)]).validate_python(field)
        except ValidationError:
            # not an 8 digit number (school id)
            pass
        else:
            raise ValueError(f"'{field}' is a possible school district ID - people data goes in the roster, not the repo")
        return

    if isinstance(field, dict):
        for value in field.values():
            lint_fields(value)
    elif isinstance(field, list):
        for value in field:
            lint_fields(value)


def get_cycling_requirements(requirements: list[str] | str | None) -> str | None:
    """Checks whether the provided requirements cycle.

    All requirements reference a tree ID. If two trees require
    each other, then it is considered 'cycling' and a string
    of the invalid one (only the ones provided in the `
    requirements` field) is returned. If no requirements cycle,
    then None is returned.

    Args:
        requirements (list[str] | str | None): The fields to check

    Returns:
        str | None: The cycling requirement or None if none is found
    """

    if requirements is None:
        return None
    for requirement in requirements:
        if not isinstance(requirement, str):
            return None
        required_item = all_items[requirement]
        item_requirement = required_item.get("requires", None)
        try:
            if get_cycling_requirements(item_requirement) is not None:
                return requirement
        except RecursionError:
            return requirement


def validate_yaml():
    """Validates skill tree definitions - if a `ValidationError` occurs during
    validation, the exception is printed along with it's location, what went
    wrong, and the input value."""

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

    if not success:
        print("validation failed - fix the errors then try again")
        sys.exit(1)

    # validation occurs twice because we need to know ids before we can resolve
    # the requires field. the validator does not know ALL of the ids the first
    # time it goes through the tree, which is why it has to be iterated through
    # twice so it knows all valid ids to resolve requirements to
    print("resolving requirements...")
    for file in glob.glob('content/raptacon/trees/*.yml', recursive=True):
        entries = yaml.safe_load(open(file))
        filename = Path(file).name
        try:
            SkillTree.model_validate(entries, context={"filename": filename, "second_pass": True})
        except ValidationError as e:
            # filter out other validation errors that have already been printed
            errors = [error for error in e.errors() if error["loc"][-1] == "requires"]
            if errors:
                validation_error = ValidationError.from_exception_data(
                    title=filename,
                    line_errors=errors,
                )
                traceback.print_exception(validation_error, colorize=True)
                success = False

    if not success:
        print("resolving requirements failed - fix the errors then try again")
        sys.exit(1)

    print('all yaml valid')


if __name__ == "__main__":
    validate_yaml()
