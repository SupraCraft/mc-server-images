# R05 first RED: static preflight

Run 47483682736, native job 145560256659, initial head 3dba0b01d7b8f7862a09e8622a53bf26b99ec81f. Python compiler rejected line 48 before launching any server: SyntaxError: f-string: single '}' is not allowed. Extra closing brace in literal filler-slot NBT predicate. Remove only the extra brace; no change to DOE or native acceptance criteria. Original design job PASS (180 cells), archive job PASS; do not repeat either passed job. Corrective push executes native only (no [r05-all] commit tag).
