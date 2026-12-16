// L11.09: portal words. Each line is one group of interchangeable search words. A query word that is a
// member of a group matches a lot when ANY member of the group matches (OR inside a group, AND across
// query words, as before). Members are written the way normalize() leaves text, so the existing spelling
// rewrites win: "bhawan" and "compound wall" never reach this table because normalize() turns them into
// "bhavan" and "boundary wall" first.
//
// A member matches a WHOLE WORD only: "nala" is not found inside "nalanda" or "chinchali", "pul" not in
// "pulse" or "popular", "jal" not in "jalandhar", "well" not in "wellness". Exact members also accept a plain
// plural ("roads", "nalas", "nalis", "naliyon"). A trailing "*" lets the member start a longer word
// ("drain*" finds drainage, "build*"-style growth), used only where no false friend exists.
// Deliberately absent: "path" (pathology, pathway), place names (the district filter handles those).
export const synonymGroups: string[][] = [
  ['road*', 'roads', 'sadak', 'sarak', 'marg', 'सड़क*', 'सडक*'],                       // marg: "Gandhi Marg"; "marg*" would hit margin
  ['drain*', 'drainage', 'nali', 'nala', 'naala', 'nallah', 'nullah', 'नाली*', 'नाला*'],  // "nala*" would hit nalanda
  ['bridge*', 'pul', 'puliya', 'pulia', 'पुल', 'पुलिया*'],                    // पुल exact: पुलिस is police
  ['building*', 'bhavan', 'imarat', 'भवन*', 'इमारत*'],                        // bhawan is rewritten to bhavan by normalize()
  ['school*', 'vidyalaya', 'विद्यालय*', 'स्कूल*'],
  ['pond', 'talab', 'talaab', 'pokhar', 'pokhra', 'तालाब*', 'पोखर*'],         // pond exact: pondicherry
  ['well', 'kuan', 'kuwa', 'कुआं', 'कुआँ'],                                   // well exact: wellness
  ['hand pump', 'handpump', 'chapakal', 'चापाकल*'],                           // phrase member, matched as a phrase
  ['water*', 'jal', 'जल', 'pani', 'पानी'],                                    // jal exact: jalandhar; pani exact: panipat
  ['repair*', 'repairs', 'repairing', 'marammat', 'मरम्मत*'],                    // repair* covers titles; the plain words are listed so they work as a query too
  ['construction*', 'nirman', 'निर्माण*'],
  ['hospital*', 'aspatal', 'अस्पताल*'],
  ['electric*', 'electricity', 'electrical', 'bijli', 'बिजली*'],                                           // electric* covers titles; the plain words work as a query too
  ['toilet*', 'shauchalay', 'शौचालय*'],
  ['boundary wall', 'chahardiwari', 'चहारदीवारी*'],                            // phrase member; "compound wall" arrives as "boundary wall"
];

// needle: what to look for in text padded with spaces. exact: the word must end there (plus a plural ending).
export type Term = { text: string; needle: string; exact: boolean };
export type Unit = { literal: Term; alts: Term[] };

const endings = new Set(['', 's', 'es', 'yon']);

// Build the matcher. `fold` is the search normalizer, so table words and query words fold identically.
export function makeSynonyms(fold: (text: string) => string, groups = synonymGroups) {
  const byMember = new Map<string, { group: Term[]; term: Term }>();
  const longest = { value: 1 };
  const term = (raw: string): Term => {
    const prefix = raw.endsWith('*');
    const text = fold(prefix ? raw.slice(0, -1) : raw);
    return /\d/.test(text) ? { text, needle: text, exact: false } : { text, needle: ' ' + text, exact: !prefix };
  };
  for (const raw of groups) {
    const members = raw.map(term);
    members.forEach(m => {
      if (byMember.has(m.text)) throw new Error('Synonym word in two groups: ' + m.text);
      byMember.set(m.text, { group: members, term: m });
      longest.value = Math.max(longest.value, m.text.split(' ').length);
    });
  }
  // A typed word that is in no group starts a word; one with a digit stays a substring, as before.
  const plain = (text: string): Term => ({ text, needle: /\d/.test(text) ? text : ' ' + text, exact: false });
  // Query words become units. A phrase member ("hand pump") is read before its single words.
  function units(tokens: string[]): Unit[] {
    const out: Unit[] = [];
    for (let i = 0; i < tokens.length;) {
      let hit: { group: Term[]; term: Term } | undefined, size = 1;
      for (let n = Math.min(longest.value, tokens.length - i); n >= 1 && !hit; n--) {
        hit = byMember.get(tokens.slice(i, i + n).join(' '));
        if (hit) size = n;
      }
      out.push(hit ? { literal: hit.term, alts: hit.group.filter(m => m !== hit!.term) } : { literal: plain(tokens[i]), alts: [] });
      i += size;
    }
    return out;
  }
  return { units, groups: [...new Set([...byMember.values()].map(v => v.group))].map(g => g.map(m => m.text)) };
}

export function has(padded: string, { needle, exact }: Term) {
  let at = padded.indexOf(needle);
  if (!exact) return at >= 0;
  while (at >= 0) {
    const end = padded.indexOf(' ', at + needle.length);
    if (endings.has(padded.slice(at + needle.length, end))) return true;
    at = padded.indexOf(needle, at + 1);
  }
  return false;
}

// Word index over every lot's text: which lots hold a word, without scanning each lot per query.
// A one-word term resolves by looking words up (exact) or by binary search over the sorted words (word start).
// A phrase or a digit term is not indexed; the caller scans for those.
// L11.11: the postings are kept per edition (Postings) over stable lot numbers, so a rebuild after a deadline passes
// only maps those numbers to the rebuilt catalogue's lot ids instead of indexing every word again.
export type Postings = { words: Map<string, number[]>; sorted?: string[]; count: number };
export const newPostings = (): Postings => ({ words: new Map(), count: 0 });
// Index one lot's distinct words under a new stable number.
export function enter(postings: Postings, words: string[]) {
  const number = postings.count++;
  for (const w of words) {
    const list = postings.words.get(w);
    if (list) list.push(number); else postings.words.set(w, [number]);
  }
  postings.sorted = undefined;
  return number;
}

export function makeVocabulary(size: number, postings: Postings) {
  // Stable lot number -> id in this catalogue, or -1 for a lot this catalogue does not hold.
  const ids = new Int32Array(postings.count).fill(-1);
  const indexable = (t: Term) => !t.needle.includes(' ', 1) && t.needle[0] === ' ';
  return {
    add(lot: number, number: number) { ids[number] = lot; },
    indexable,
    lots(t: Term): Uint8Array {
      const hit = new Uint8Array(size);
      const mark = (w: string) => {
        for (const number of postings.words.get(w) ?? []) { const lot = ids[number]; if (lot >= 0) hit[lot] = 1; }
      };
      if (t.exact) {
        for (const e of endings) mark(t.text + e);
      } else {
        const words = postings.sorted ??= [...postings.words.keys()].sort();
        let low = 0, high = words.length;
        while (low < high) {
          const mid = (low + high) >>> 1;
          if (words[mid] < t.text) low = mid + 1; else high = mid;
        }
        for (let i = low; i < words.length && words[i].startsWith(t.text); i++) mark(words[i]);
      }
      return hit;
    },
  };
}
