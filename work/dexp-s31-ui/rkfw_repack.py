from hashlib import md5
from pathlib import Path
import sys

original_path, update_path, output_path = map(Path, sys.argv[1:])
original = original_path.read_bytes()
update = update_path.read_bytes()
assert original[:4] == b"RKFW"
assert original[-32:] == bytes.fromhex("3532336664613637636530333162316638356463626464663266316135323264")
assert md5(original[:-32]).hexdigest() == "523fda67ce031b1f85dcbddf2f1a522d"
result = bytearray(original)
result[148348:148348 + len(update)] = update
checksum = md5(result[:-32]).hexdigest().encode("ascii")
result[-32:] = checksum
output_path.write_bytes(result)
written = output_path.read_bytes()
assert written[148348:148348 + len(update)] == update
assert written[:148348] == original[:148348]
assert written[148348 + len(update):-32] == original[148348 + len(update):-32]
assert written[-32:] == md5(written[:-32]).hexdigest().encode("ascii")
assert len(written) == len(original)
print(output_path)
print(f"MD5: {checksum.decode()}")
print(f"Size: {len(written)}")
