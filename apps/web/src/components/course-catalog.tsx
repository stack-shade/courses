"use client";

import { useMemo, useState } from "react";
import { Search } from "lucide-react";
import { withBase } from "@/lib/site";

export interface CourseListing {
  slug: string;
  title: string;
  description: string;
  level: string;
  status: string;
  category: string;
  topics: string[];
  format: "full-course" | "mini-course";
  estimatedHours?: number;
  badges: string[];
  href: string;
  isReady: boolean;
  meta: string[];
}

function labelForStatus(course: CourseListing) {
  if (course.status === "published") return "Published";
  if (course.status === "planned") return "Planned";
  if (!course.isReady) return "Coming soon";
  if (course.status === "draft") return "Draft";
  return "In progress";
}

function badgeClass(label: string) {
  return label.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}

function CourseCard({ course }: { course: CourseListing }) {
  const content = (
    <>
      <div className="ss-course-card__topline">
        <span className="ss-course-card__category">{course.category}</span>
        <span className={"ss-course-card__status ss-course-card__status--" + badgeClass(course.status)}>
          {labelForStatus(course)}
        </span>
      </div>

      <div className="ss-course-card__heading">
        <h3>{course.title}</h3>
        <p>{course.description}</p>
      </div>

      <div className="ss-course-card__badges" aria-label="Course attributes">
        <span className="ss-course-badge ss-course-badge--level">{course.level}</span>
        <span className="ss-course-badge ss-course-badge--format">
          {course.format === "mini-course" ? "Mini-course" : "Full course"}
        </span>
        {course.badges.slice(0, 3).map((badge) => (
          <span key={badge} className={"ss-course-badge ss-course-badge--" + badgeClass(badge)}>
            {badge}
          </span>
        ))}
      </div>

      {course.topics.length > 0 && (
        <div className="ss-course-card__topics" aria-label="Topics">
          {course.topics.slice(0, 4).map((topic) => <span key={topic}>{topic}</span>)}
        </div>
      )}

      <div className="ss-course-card__footer">
        <span>
          {course.estimatedHours ? "~" + course.estimatedHours + " learner hours" : "Self-paced"}
          {course.meta.length > 0 ? " · " + course.meta.slice(0, 2).join(" · ") : ""}
        </span>
        <span className="ss-course-card__action">
          {course.isReady ? "Explore course ↗" : "On the roadmap"}
        </span>
      </div>
    </>
  );

  return course.isReady ? (
    <a className="ss-course-card ss-course-card--link" href={withBase(course.href)} aria-label={"Explore " + course.title}>
      {content}
    </a>
  ) : (
    <article className="ss-course-card ss-course-card--planned" aria-label={course.title + ", planned"}>
      {content}
    </article>
  );
}

export function CourseCatalog({ courses }: { courses: CourseListing[] }) {
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("all");
  const [format, setFormat] = useState("all");
  const [tag, setTag] = useState("all");
  const [status, setStatus] = useState("all");

  const categories = useMemo(
    () => [...new Set(courses.map((course) => course.category))].sort((a, b) => a.localeCompare(b)),
    [courses],
  );
  const tags = useMemo(
    () => [...new Set(courses.flatMap((course) => course.badges))].sort((a, b) => a.localeCompare(b)),
    [courses],
  );

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return courses.filter((course) => {
      const searchable = [
        course.title, course.description, course.category, course.level,
        ...course.topics, ...course.badges,
      ].join(" ").toLowerCase();
      return (
        (!needle || searchable.includes(needle)) &&
        (category === "all" || course.category === category) &&
        (format === "all" || course.format === format) &&
        (tag === "all" || course.badges.includes(tag)) &&
        (status === "all" || (status === "ready" ? course.isReady : !course.isReady))
      );
    });
  }, [courses, query, category, format, tag, status]);

  const readyCount = courses.filter((course) => course.isReady).length;
  const miniCount = courses.filter((course) => course.format === "mini-course").length;
  const hasFilters = Boolean(query || category !== "all" || format !== "all" || tag !== "all" || status !== "all");

  function clearFilters() {
    setQuery("");
    setCategory("all");
    setFormat("all");
    setTag("all");
    setStatus("all");
  }

  return (
    <div className="ss-catalog">
      <div className="ss-catalog__stats" aria-label="Catalogue overview">
        <div><strong>{courses.length}</strong><span>learning paths</span></div>
        <div><strong>{readyCount}</strong><span>available now</span></div>
        <div><strong>{miniCount}</strong><span>mini-courses</span></div>
      </div>

      <div className="ss-catalog__toolbar">
        <label className="ss-catalog__search">
          <Search aria-hidden="true" size={18} />
          <span className="sr-only">Search courses</span>
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.currentTarget.value)}
            placeholder="Search JavaScript, APIs, security…"
            autoComplete="off"
          />
          {query && <button type="button" onClick={() => setQuery("")} aria-label="Clear search">×</button>}
        </label>

        <label className="ss-catalog__select">
          <span>Category</span>
          <select value={category} onChange={(event) => setCategory(event.currentTarget.value)}>
            <option value="all">All categories</option>
            {categories.map((item) => <option key={item} value={item}>{item}</option>)}
          </select>
        </label>

        <label className="ss-catalog__select">
          <span>Format</span>
          <select value={format} onChange={(event) => setFormat(event.currentTarget.value)}>
            <option value="all">All formats</option>
            <option value="full-course">Full courses</option>
            <option value="mini-course">Mini-courses</option>
          </select>
        </label>

        <label className="ss-catalog__select">
          <span>Production tag</span>
          <select value={tag} onChange={(event) => setTag(event.currentTarget.value)}>
            <option value="all">All tags</option>
            {tags.map((item) => <option key={item} value={item}>{item}</option>)}
          </select>
        </label>
      </div>

      <div className="ss-catalog__status-filters" aria-label="Filter by availability">
        <span>Show:</span>
        {[
          ["all", "Everything"],
          ["ready", "Available now"],
          ["planned", "Roadmap"],
        ].map(([value, label]) => (
          <button
            type="button"
            key={value}
            className={status === value ? "is-active" : ""}
            aria-pressed={status === value}
            onClick={() => setStatus(value)}
          >
            {label}
          </button>
        ))}
        <span className="ss-catalog__result-count" aria-live="polite">
          {filtered.length} of {courses.length}
        </span>
        {hasFilters && <button type="button" className="ss-catalog__clear" onClick={clearFilters}>Clear filters</button>}
      </div>

      {filtered.length > 0 ? (
        <div className="ss-course-grid">
          {filtered.map((course) => <CourseCard key={course.slug} course={course} />)}
        </div>
      ) : (
        <div className="ss-catalog__empty">
          <strong>No matching courses</strong>
          <p>Try another search term or clear one of the filters.</p>
          <button type="button" onClick={clearFilters}>Clear filters</button>
        </div>
      )}

      <p className="ss-catalog__note">
        Production tags are planning hints, not course-quality scores. “Quick to make” and “Easy to produce” are estimates;
        roadmap items are outlines only and are not presented as published lessons.
      </p>
    </div>
  );
}
