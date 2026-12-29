sphinxcontrib-opencontracting |release|
=======================================

.. include:: ../README.rst

.. _field-description:

field-description
-----------------

With a ``schema.json`` file like:

.. code-block:: json

   {
     "properties": {
       "field": {
         "description": "A description"
       }
     }
   }

Use:

.. code-block:: rst

   .. field-description:: schema.json /properties/field


To render:

.. field-description:: schema.json /properties/field

.. _schema-references:

schema-references
-----------------

To list the fields that reference the ``Document`` definition, use:

.. code-block:: rst

   .. schema-references:: release-schema.json /definitions/Document

For example, if the items of the ``Tender`` object's ``documents`` array reference ``#/definitions/Document``, the list includes a link to ``Tender/documents``. The directive lists direct references from the root schema and its definitions, including references in nested properties. It omits the list if there are no matches.

To create the link targets, use the ``:addtargets:`` option of the ``jsonschema`` directive from `sphinxcontrib-opendataservices-jsonschema <https://github.com/OpenDataServices/sphinxcontrib-opendataservices-jsonschema>`__. For example, on the page describing ``Tender``:

.. code-block:: rst

   .. jsonschema:: release-schema.json
      :pointer: /definitions/Tender
      :addtargets:

.. _code-description:

code-description
-----------------

With a ``codelist.csv`` file like:

.. code-block:: none

   Code,Title,Description
   a,A,A description
   b,B,B description

Use:

.. code-block:: rst

   .. code-description:: codelist.csv a

To render:

.. code-description:: codelist.csv a

.. _extensionexplorerlinklist:

extensionexplorerlinklist
-------------------------

Add to the ``conf.py`` file:

.. code-block:: python

   extension_versions = {
       'bids': 'v1.1.5',
       'lots': 'v1.1.5',
   }

Use:

.. code-block:: rst

   .. extensionexplorerlinklist::


To render:

.. extensionexplorerlinklist::

.. _extensionlist:

extensionlist
-------------

Add to the ``conf.py`` file:

.. code-block:: python

   extension_versions = {
       'bids': 'v1.1.5',
       'lots': 'v1.1.5',
   }

Use:

.. code-block:: rst

   .. extensionlist:: The following extensions are available for the tender section
      :list: tender


To render:

.. extensionlist:: The following extensions are available for the tender section
   :list: tender

.. _workedexample:

workedexample and workedexamplelist
-----------------------------------

Use:

.. code-block:: rst

   .. workedexample:: Unsuccessful tender
      :tag: tender

   .. workedexamplelist:: The following worked examples are available for the tender section
      :tag: tender

Where:

- The ``workedexample`` directive is used at the top of a section to mark the content as a worked example. Its argument is used as the text of the hyperlink rendered by the ``workedexamplelist`` directive. Tag the worked example with one or more comma-separated tags, using the ``tags`` option.
- The ``workedexamplelist`` directive is used to list all the worked examples tagged with the specified ``tag``.

To render:

.. workedexample:: Unsuccessful tender
   :tags: tender

.. workedexamplelist:: The following extensions are available for the tender section
   :tag: tender

.. toctree::
   :caption: Contents
   :maxdepth: 1

   changelog

Copyright (c) 2020 Open Contracting Partnership, released under the BSD license
