/**
 * The signed-in member's own name as the current site shows it. A Chinese nickname reads in pinyin
 * on the English site (`name_latin`, editable in settings); other members' names already arrive in the
 * right form from the API.
 */
export function ownName(me: { display_name: string; username: string; name_latin?: string }, locale: string): string {
  if (locale === "en" && me.name_latin) return me.name_latin;
  return me.display_name || me.username;
}
