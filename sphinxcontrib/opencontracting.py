import csv
import json
import os
from functools import lru_cache
from pathlib import Path

import jsonpointer
import requests
from docutils import nodes
from docutils.parsers.rst import Directive, directives
from myst_parser.config.main import MdParserConfig
from myst_parser.mdit_to_docutils.base import DocutilsRenderer, make_document
from myst_parser.parsers.mdit import create_md_parser
from ocdsextensionregistry import ExtensionRegistry
from sphinx import addnodes
from sphinx.errors import SphinxError

try:
    from docutils.parsers.rst.roles import normalize_options
except ImportError:
    from docutils.parsers.rst.roles import set_classes as normalize_options

live_branch = os.getenv("GITHUB_REF_NAME", "") in {"1.0", "1.1", "latest"}
url_prefix = "https://raw.githubusercontent.com/open-contracting/extension_registry/main/"
extensions_url = f"{url_prefix}extensions.csv"
extension_versions_url = f"{url_prefix}extension_versions.csv"
extension_explorer_template = "https://extensions.open-contracting.org/{}/extensions/{}/{}/"
WORKEDEXAMPLE_ENV_ATTRIBUTE = "workedexample_all_worked_examples"


# to_docutils was removed in myst-parser>=0.18.
def to_docutils(text):
    # Code is similar to myst_parser.parsers.docutils_.Parser.parse.
    parser = create_md_parser(MdParserConfig(), DocutilsRenderer)
    parser.options["document"] = make_document()
    return parser.render(text)


@lru_cache
def get_extension_explorer_extensions_json():
    return requests.get("https://extensions.open-contracting.org/extensions.json", timeout=10).json()


class Error(SphinxError):
    category = "sphinxcontrib-opencontracting error"


class SchemaDirective(Directive):
    required_arguments = 2

    def read_schema(self, pointer):
        env = self.state.document.settings.env
        path = Path(env.doc2path(env.docname)).parent / self.arguments[0]
        env.note_dependency(path)

        try:
            with path.open(encoding="utf-8") as f:
                schema = json.load(f)
                return schema, jsonpointer.resolve_pointer(schema, pointer)
        except FileNotFoundError:
            raise self.error(f"JSON Schema file not found: {path}") from None
        except PermissionError:
            raise self.error(f"JSON Schema file not readable: {path}") from None
        except json.JSONDecodeError:
            raise self.error(f"JSON Schema file not valid: {path}") from None
        except jsonpointer.JsonPointerException:
            raise self.error(f"Pointer '{pointer}' not found: {path}") from None


class FieldDescription(SchemaDirective):
    def run(self):
        _, description = self.read_schema(f"{self.arguments[1]}/description")

        block_quote = nodes.block_quote(
            "", *to_docutils(description).children, classes=["directive--field-description"]
        )

        return [block_quote]


def referencing_properties(schema, ref, prefix=""):
    # Follow inline objects and arrays, but never expand a reference into another definition.
    for name, prop in schema.get("properties", {}).items():
        if not isinstance(prop, dict):
            continue
        path = prefix + name
        child = prop.get("items", prop)
        if not isinstance(child, dict):
            continue
        if child.get("$ref") == ref:
            yield path
        elif "$ref" not in child:
            yield from referencing_properties(child, ref, path + ("/0/" if "items" in prop else "/"))


class SchemaReferences(SchemaDirective):
    def run(self):
        filename, pointer = self.arguments
        schema, _ = self.read_schema(pointer)
        basename = Path(filename).name
        items = []

        for name, definition in [("", schema), *schema.get("definitions", {}).items()]:
            if not isinstance(definition, dict):
                continue
            parent = f"/definitions/{name}" if name else ""
            for path in referencing_properties(definition, f"#{pointer}"):
                # Match the targets added by the jsonschema directive's :addtargets: option.
                target = f"{basename},{parent},{path}"
                text = f"{name}/{path}" if name else path
                reference = addnodes.pending_xref(
                    "",
                    nodes.literal("", text),
                    refdomain="std",
                    reftype="ref",
                    reftarget=target.lower(),
                    refexplicit=True,
                    refwarn=True,
                )
                reference.source, reference.line = self.state_machine.get_source_and_line(self.lineno)
                items.append(nodes.list_item("", nodes.paragraph("", "", reference)))

        return [nodes.bullet_list("", *items)] if items else []


class CodeDescription(Directive):
    required_arguments = 2

    def run(self):
        config = self.state.document.settings.env.config
        language = config.overrides.get("language", "en")
        try:
            headers = config.codelist_headers[language]
        except KeyError:
            raise self.error(f"codelist_headers in conf.py is missing a '{language}' key") from None

        filename = self.arguments[0]
        code = self.arguments[1]

        env = self.state.document.settings.env
        path = Path(env.doc2path(env.docname)).parent / filename
        env.note_dependency(path)

        try:
            with path.open(encoding="utf-8") as f:
                reader = csv.DictReader(f)
                description = next(row[headers["description"]] for row in reader if row[headers["code"]] == code)
        except FileNotFoundError:
            raise self.error(f"CSV codelist file not found: {path}") from None
        except PermissionError:
            raise self.error(f"CSV codelist file not readable: {path}") from None
        except KeyError as e:
            raise self.error(f"Column {e} not found ({', '.join(reader.fieldnames)}): {path}") from None
        except StopIteration:
            raise self.error(f"Value '{code}' not found in column '{headers['code']}': {path}") from None

        block_quote = nodes.block_quote(
            "", *to_docutils(description).children, classes=["directive--code-description"]
        )

        return [block_quote]


class ExtensionExplorerLinkList(Directive):
    def run(self):
        config = self.state.document.settings.env.config
        extension_versions = config.extension_versions
        language = config.overrides.get("language", "en")

        items = []
        extensions = get_extension_explorer_extensions_json()

        for identifier, version in extension_versions.items():
            try:
                name = extensions[identifier]["versions"][version]["metadata"]["name"]
            except KeyError:
                raise self.error(f"{identifier}=={version} is not in the extension registry") from None

            if language not in name:
                language = "en"

            url = extension_explorer_template.format(language, identifier, version)

            text = name[language]
            if version != "master":
                text += f" ({version})"

            reference = nodes.reference("", text, refuri=url)
            paragraph = nodes.paragraph("", "", reference)
            item = nodes.list_item("", paragraph)
            items.append(item)

        return [nodes.bullet_list("", *items)]


class ExtensionList(Directive):
    required_arguments = 1
    final_argument_whitespace = True
    option_spec = {"class": directives.class_option, "name": directives.unchanged, "list": directives.unchanged}

    def run(self):
        config = self.state.document.settings.env.config
        extension_versions = config.extension_versions
        language = config.overrides.get("language", "en")

        extension_list_name = self.options.pop("list", "")
        normalize_options(self.options)

        admonition_node = nodes.admonition("", **self.options)
        self.add_name(admonition_node)

        title_text = self.arguments[0]

        textnodes, _ = self.state.inline_text(title_text, self.lineno)

        title = nodes.title(title_text, "", *textnodes)
        title.line = 0
        title.source = "extension_list_" + extension_list_name
        admonition_node += title
        if "classes" not in self.options:
            admonition_node["classes"] += ["admonition", "note"]

        admonition_node["classes"] += ["extension_list"]
        admonition_node["ids"] += ["extensionlist-" + extension_list_name]

        definition_list = nodes.definition_list()
        definition_list.line = 0

        # Only list core extensions whose version matches the version specified in `conf.py` and whose category matches
        # the category specified by the directive's `list` option.

        registry = ExtensionRegistry(extension_versions_url, extensions_url)

        num = 0
        for identifier, version in extension_versions.items():
            extension = registry.get(id=identifier, core=True, version=version)
            if extension_list_name and extension.category != extension_list_name:
                continue

            # Avoid "403 Client Error: rate limit exceeded for url" on development branches.
            try:
                metadata = extension.metadata
            except requests.HTTPError:
                if live_branch:
                    raise
                metadata = {"name": {"en": identifier}, "description": {"en": identifier}}

            name = metadata["name"]["en"]
            description = metadata["description"]["en"]

            some_term, _ = self.state.inline_text(name, self.lineno)
            some_def, _ = self.state.inline_text(description, self.lineno)

            link = nodes.reference(name, "", *some_term)
            link["refuri"] = extension_explorer_template.format(language, identifier, version)
            link["translatable"] = True
            link.source = "extension_list_" + extension_list_name
            link.line = num + 1

            term = nodes.term(name, "", link)

            definition_list += term

            text = nodes.paragraph(description, "", *some_def)
            text.source = "extension_list_" + extension_list_name
            text.line = num + 1
            definition_list += nodes.definition(description, text)

        if extension_list_name and not registry.filter(category=extension_list_name):
            raise self.warning(f"No extensions have category {extension_list_name} in extensionlist directive")

        admonition_node += definition_list

        community = "The following are community extensions and are not maintained by Open Contracting Partnership."
        community_text, _ = self.state.inline_text(community, self.lineno)

        community_paragraph = nodes.paragraph(community, *community_text)
        community_paragraph["classes"] += ["hide"]
        community_paragraph.source = "extension_list_" + extension_list_name
        community_paragraph.line = num + 2

        admonition_node += community_paragraph

        return [admonition_node]


class worked_example_list(nodes.General, nodes.Element):  # noqa: N801
    pass


class worked_example(nodes.General, nodes.Element):  # noqa: N801
    pass


def visit_worked_example(self, node):
    self.visit_paragraph(node)


def depart_worked_example(self, node):
    self.depart_paragraph(node)


class WorkedExampleList(Directive):
    required_arguments = 1
    final_argument_whitespace = True
    option_spec = {"tag": directives.unchanged}

    def run(self):
        title = self.arguments[0]
        tag = self.options.pop("tag", "")

        return [worked_example_list(tag=tag, title=title)]


class WorkedExample(Directive):
    required_arguments = 1
    final_argument_whitespace = True
    option_spec = {"tags": directives.unchanged}

    def run(self):
        env = self.state.document.settings.env

        title = self.arguments[0]
        tags = self.options.pop("tags", "")

        target_id = f"worked-example-{env.new_serialno('worked-example')}"
        target_node = nodes.target("", "", ids=[target_id])

        node = worked_example()

        if not hasattr(env, WORKEDEXAMPLE_ENV_ATTRIBUTE):
            setattr(env, WORKEDEXAMPLE_ENV_ATTRIBUTE, [])

        getattr(env, WORKEDEXAMPLE_ENV_ATTRIBUTE).append(
            {
                "docname": env.docname,
                "lineno": self.lineno,
                "target": target_node,
                "title": title,
                "tags": tags,
            }
        )

        return [target_node, node]


def purge_worked_examples(app, env, docname):
    if not hasattr(env, WORKEDEXAMPLE_ENV_ATTRIBUTE):
        return

    setattr(
        env,
        WORKEDEXAMPLE_ENV_ATTRIBUTE,
        [example for example in getattr(env, WORKEDEXAMPLE_ENV_ATTRIBUTE) if example["docname"] != docname],
    )


def merge_worked_examples(app, env, docnames, other):
    if not hasattr(env, WORKEDEXAMPLE_ENV_ATTRIBUTE):
        setattr(env, WORKEDEXAMPLE_ENV_ATTRIBUTE, [])

    if hasattr(other, WORKEDEXAMPLE_ENV_ATTRIBUTE):
        getattr(env, WORKEDEXAMPLE_ENV_ATTRIBUTE).extend(getattr(other, WORKEDEXAMPLE_ENV_ATTRIBUTE))


def process_worked_example_nodes(app, doctree, fromdocname):
    env = app.builder.env

    if not hasattr(env, WORKEDEXAMPLE_ENV_ATTRIBUTE):
        setattr(env, WORKEDEXAMPLE_ENV_ATTRIBUTE, [])

    for node in doctree.findall(worked_example_list):
        title = node["title"]
        tag = node["tag"]

        title_node = nodes.title("", title)
        admonition_node = nodes.admonition("")
        admonition_node["classes"] += ["note"]
        admonition_node += title_node

        items = []
        for example in getattr(env, WORKEDEXAMPLE_ENV_ATTRIBUTE):
            if tag not in example["tags"].split(","):
                continue

            uri = f"{app.builder.get_relative_uri(fromdocname, example['docname'])}#{example['target']['refid']}"
            reference = nodes.reference("", example["title"], refuri=uri)
            reference["translatable"] = True

            paragraph = nodes.paragraph("", "", reference)
            item = nodes.list_item("", paragraph)
            items.append(item)

        if not items:
            raise Error(f"No worked examples are tagged with {tag}")

        admonition_node += nodes.bullet_list("", *items)
        node.replace_self(admonition_node)


def setup(app):
    app.add_directive("field-description", FieldDescription)
    app.add_directive("schema-references", SchemaReferences)
    app.add_directive("code-description", CodeDescription)
    app.add_directive("extensionexplorerlinklist", ExtensionExplorerLinkList)
    app.add_directive("extensionlist", ExtensionList)
    app.add_directive("workedexample", WorkedExample)
    app.add_directive("workedexamplelist", WorkedExampleList)

    app.add_node(worked_example_list)
    app.add_node(
        worked_example,
        html=(visit_worked_example, depart_worked_example),
        latex=(visit_worked_example, depart_worked_example),
        text=(visit_worked_example, depart_worked_example),
    )

    app.connect("doctree-resolved", process_worked_example_nodes)
    app.connect("env-purge-doc", purge_worked_examples)
    app.connect("env-merge-info", merge_worked_examples)

    app.add_config_value("extension_versions", {}, rebuild=True)
    app.add_config_value(
        "codelist_headers",
        {
            "en": {"code": "Code", "description": "Description"},
            "es": {"code": "Código", "description": "Descripción"},
            "fr": {"code": "Code", "description": "Description"},
            "it": {"code": "Codice", "description": "Descrizione"},
        },
        rebuild=True,
    )
