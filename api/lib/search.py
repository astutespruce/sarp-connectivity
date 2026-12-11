import hashlib


def calculate_trigram_mask(terms: list[str]) -> int:
    """Calculate trigrams from list of terms in a way that matches how they are
    calculated in DuckDB so that we can do a fast first-pass bloom filter.
    """
    mask = 0
    for term in terms:
        for i in range(len(term) - 2):
            tg = term[i : i + 3].encode("utf-8")
            digest = hashlib.md5(tg).digest()
            # extract 64 bits from the hash value to add to the mask
            lower_64 = int.from_bytes(digest[8:], "little")
            mask |= 1 << (lower_64 & 63)
    return mask
