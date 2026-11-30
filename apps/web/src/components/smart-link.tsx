"use client";

import NextLink from "next/link";
import { forwardRef, type AnchorHTMLAttributes } from "react";
import { SITE } from "@/lib/site";

type Props = AnchorHTMLAttributes<HTMLAnchorElement> & { href: string };

/**
 * Link component for Astryx's LinkProvider. Page routes use next/link (which
 * adds the /courses base path); files such as .pptx downloads, hashes and
 * external URLs use a plain anchor.
 */
export const SmartLink = forwardRef<HTMLAnchorElement, Props>(function SmartLink({ href, ...rest }, ref) {
  const isExternal = /^[a-z]+:/i.test(href) || href.startsWith("//");
  const isHash = href.startsWith("#");
  const isFile = /\.(pptx|pdf|zip|json|txt|xml|py)(#.*)?$/i.test(href);
  if (isExternal || isHash) return <a ref={ref} href={href} {...rest} />;
  if (isFile) return <a ref={ref} href={href.startsWith("/") ? SITE.basePath + href : href} {...rest} />;
  return <NextLink ref={ref} href={href} {...rest} />;
});
