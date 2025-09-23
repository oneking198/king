"""A minimal BeautifulSoup-compatible parser for controlled HTML snippets."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Iterable, List, Optional


class Tag:
    def __init__(self, element: ET.Element) -> None:
        self._element = element

    def find(self, name: Optional[str] = None, class_: Optional[str] = None):
        for child in self._element.iter():
            if child is self._element:
                continue
            if name and child.tag != name:
                continue
            if class_ and class_ not in child.attrib.get("class", "").split():
                continue
            return Tag(child)
        return None

    def find_all(self, name: Optional[str] = None) -> List["Tag"]:
        tags = []
        for child in self._element.iter():
            if child is self._element:
                continue
            if name and child.tag != name:
                continue
            tags.append(Tag(child))
        return tags

    def get(self, key: str, default: Optional[str] = None) -> Optional[str]:
        return self._element.attrib.get(key, default)

    def has_attr(self, key: str) -> bool:
        return key in self._element.attrib

    def get_text(self, strip: bool = False) -> str:
        text = "".join(self._element.itertext())
        return text.strip() if strip else text

    def __getitem__(self, key: str) -> str:
        return self._element.attrib[key]


class BeautifulSoup:
    def __init__(self, markup: str, parser: str = "html.parser") -> None:
        wrapper = f"<root>{markup}</root>"
        self._root = ET.fromstring(wrapper)

    def select(self, selector: str) -> List[Tag]:
        if "." in selector:
            tag_name, class_name = selector.split(".", 1)
        else:
            tag_name, class_name = selector, None

        matches: List[Tag] = []
        for element in self._root.iter(tag_name):
            if element is self._root:
                continue
            if class_name and class_name not in element.attrib.get("class", "").split():
                continue
            matches.append(Tag(element))
        return matches

    def find_all(self, name: str) -> Iterable[Tag]:
        for element in self._root.iter(name):
            if element is self._root:
                continue
            yield Tag(element)
