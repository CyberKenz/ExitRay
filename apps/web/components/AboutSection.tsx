import type { Lang } from "@/lib/lang";
import { pageCopy } from "@/lib/i18n";

type Props = {
  lang: Lang;
};

export function AboutSection({ lang }: Props) {
  const copy = pageCopy[lang];

  return (
    <section className="about shell" id="about" aria-labelledby="about-title">
      <div className="about-inner">
        <h2 id="about-title" className="about-title">
          {copy.about.title}
        </h2>
        <p className="about-lead">{copy.about.lead}</p>
        <ul className="about-list">
          {copy.about.items.map((item, i) => (
            <li key={i} className="about-item">
              <h3 className="about-item-title">{item.title}</h3>
              <p className="about-item-desc">{item.desc}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}