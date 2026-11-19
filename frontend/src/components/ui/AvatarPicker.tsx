"use client";

import { useTranslations } from "next-intl";
import { useId } from "react";

import { AVATAR_GROUPS, animalName, avatarSrc } from "@/content/avatars";

/**
 * Radio group over the cartoon avatar library, people first and then animals. Works inside
 * plain <form action> forms (the value posts as `name`) and reports the choice through
 * onChange for live previews.
 *
 * Pass `photo` to add a first option, value "", that keeps the member's uploaded photo.
 */
export function AvatarPicker({
  name = "avatar_preset",
  defaultValue,
  value,
  onChange,
  legend,
  help,
  photo,
  error,
}: {
  name?: string;
  defaultValue?: string;
  /** Makes the group controlled. */
  value?: string;
  onChange?: (value: string) => void;
  legend?: string;
  help?: string;
  photo?: string | null;
  error?: string;
}) {
  const t = useTranslations("avatars");
  const helpId = useId();
  const errorId = useId();
  const describedBy = [help ? helpId : "", error ? errorId : ""].filter(Boolean).join(" ") || undefined;
  const checkedProps = (v: string) =>
    value !== undefined ? { checked: value === v } : { defaultChecked: defaultValue === v };

  return (
    <fieldset className="avatar-picker" aria-describedby={describedBy}>
      <legend className="c-label">{legend ?? t("legend")}</legend>
      {help ? <p id={helpId} className="c-help avatar-picker__help">{help}</p> : null}
      {photo ? (
        <div className="avatar-picker__grid">
          <label className="avatar-picker__item avatar-picker__item--photo">
            <input type="radio" name={name} value="" {...checkedProps("")} onChange={() => onChange?.("")} />
            <img src={photo} alt={t("keepPhoto")} width={56} height={56} />
            <span className="avatar-picker__check" aria-hidden="true" />
          </label>
        </div>
      ) : null}
      {(["people", "animals"] as const).map((group) => (
        <div key={group} className="avatar-picker__group">
          <p className="avatar-picker__group-label" aria-hidden="true">
            {group === "people" ? t("groupPeople") : t("groupAnimals")}
          </p>
          <div className="avatar-picker__grid">
            {AVATAR_GROUPS[group].map((id, i) => {
              const animal = animalName(id);
              return (
                <label key={id} className="avatar-picker__item">
                  <input type="radio" name={name} value={id} {...checkedProps(id)} onChange={() => onChange?.(id)} />
                  <img
                    src={avatarSrc(id)}
                    alt={animal ? t(`animal.${animal}`) : t("option", { n: i + 1 })}
                    width={56}
                    height={56}
                    loading="lazy"
                  />
                  <span className="avatar-picker__check" aria-hidden="true" />
                </label>
              );
            })}
          </div>
        </div>
      ))}
      {error ? <p id={errorId} className="c-error">{error}</p> : null}
    </fieldset>
  );
}
