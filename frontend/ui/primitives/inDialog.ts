"use client";

import { createContext } from "react";

/** Whether this is in a dialog, which takes focus back from anything outside it that isn't modal. */
export const InDialog = createContext(false);
