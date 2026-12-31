import {test, expect} from "bun:test";
import {newer} from "../src/update.ts";

test("release ordering ignores old, same, prerelease and malformed versions",()=>{
  for (const tag of ["v1.0.0","v1.2.0","v1.2","v1.4.0-rc","../latest"])
    expect(newer(tag,"1.2 (Based on OpenCode 2.7.0)")).toBe(false);
  for (const tag of ["v1.2.1","v1.10.0","v2.0"])
    expect(newer(tag,"1.2")).toBe(true);
});
