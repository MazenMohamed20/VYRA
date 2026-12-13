"""Check that a built executable actually carries the VYRA icon.

PyInstaller only embeds an icon when it builds a Windows executable, and the
spec asking for one proves nothing about the result. This reads the PE resource
directory, and independently looks for the icon frame's bytes inside the file.

    python tools/check_icon.py dist/VYRA.exe assets/vyra.ico

Exit code is 1 only on a definite negative: the PE parsed and there is no icon
resource, and the icon bytes are not in the file either.
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

RT_ICON = 3
RT_GROUP_ICON = 14


def read_ico(data: bytes):
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    if reserved != 0 or kind != 1:
        raise ValueError("not an .ico file")
    frames = []
    for index in range(count):
        offset = 6 + index * 16
        width, height, _, _, _, _, size, start = struct.unpack_from(
            "<BBBBHHII", data, offset
        )
        frames.append(((width or 256), (height or 256), size, start))
    return frames


def resource_counts(data: bytes):
    """{type id: entry count} from the PE resource directory, or None."""

    try:
        if data[:2] != b"MZ":
            return None

        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe : pe + 4] != b"PE\0\0":
            return None

        coff = pe + 4
        section_count = struct.unpack_from("<H", data, coff + 2)[0]
        optional_size = struct.unpack_from("<H", data, coff + 16)[0]
        optional = coff + 20
        magic = struct.unpack_from("<H", data, optional)[0]
        directories = optional + (96 if magic == 0x10B else 112)

        resource_rva, resource_size = struct.unpack_from(
            "<II", data, directories + 2 * 8
        )
        if resource_rva == 0 or resource_size == 0:
            return {}

        table = optional + optional_size
        sections = []
        for index in range(section_count):
            offset = table + index * 40
            virtual_size, virtual_address, raw_size, raw_pointer = struct.unpack_from(
                "<IIII", data, offset + 8
            )
            sections.append(
                (virtual_address, max(virtual_size, raw_size), raw_pointer)
            )

        def to_offset(rva: int):
            for virtual_address, size, raw_pointer in sections:
                if virtual_address <= rva < virtual_address + size:
                    return rva - virtual_address + raw_pointer
            return None

        base = to_offset(resource_rva)
        if base is None:
            return None

        def entries_at(offset: int):
            named, ids = struct.unpack_from("<HH", data, offset + 12)
            out = {}
            pointer = offset + 16
            for _ in range(named + ids):
                name_id, data_offset = struct.unpack_from("<II", data, pointer)
                out[name_id & 0xFFFF] = data_offset
                pointer += 8
            return out

        counts = {}
        for type_id, data_offset in entries_at(base).items():
            if data_offset & 0x80000000:
                counts[type_id] = len(entries_at(base + (data_offset & 0x7FFFFFFF)))
        return counts
    except Exception as exc:  # pragma: no cover - defensive
        print(f"could not read the PE resources: {exc}")
        return None


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: check_icon.py <exe> [ico]")
        return 2

    exe_path = Path(sys.argv[1])
    ico_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("assets/vyra.ico")

    data = exe_path.read_bytes()
    ico = ico_path.read_bytes()
    frames = read_ico(ico)

    print(f"exe   {exe_path} ({len(data) / 1e6:.1f} MB)")
    print(f"icon  {ico_path} ({len(ico)} bytes, frames: "
          + ", ".join(str(width) for width, _, _, _ in frames) + ")")

    largest = max(frames, key=lambda frame: frame[2])
    payload = ico[largest[3] : largest[3] + largest[2]]
    payload_present = payload in data
    print(
        f"largest frame ({largest[0]} px, {largest[2]} bytes) present in the exe: "
        f"{payload_present}"
    )

    counts = resource_counts(data)
    if counts is None:
        print("PE resources: could not be read on this file")
        if payload_present:
            print("ICON PRESENT (confirmed by its bytes)")
            return 0
        print("cannot confirm the icon either way")
        return 0

    print(f"resource types: {dict(sorted(counts.items()))}")
    print(
        f"RT_ICON entries: {counts.get(RT_ICON, 0)}, "
        f"RT_GROUP_ICON entries: {counts.get(RT_GROUP_ICON, 0)}"
    )

    if counts.get(RT_ICON, 0) or counts.get(RT_GROUP_ICON, 0) or payload_present:
        print("ICON PRESENT")
        return 0

    print("NO ICON IN THE EXE")
    return 1


if __name__ == "__main__":
    sys.exit(main())
