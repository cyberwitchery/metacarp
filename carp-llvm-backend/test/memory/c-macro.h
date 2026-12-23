#ifndef METACARP_TEST_C_MACRO_H
#define METACARP_TEST_C_MACRO_H
#include <math.h>
#include <stdio.h>
#include <string.h>

/* takes the address of its argument, as WEXITSTATUS does on macos */
#define MACRO_HIGH_BYTE(x) ((*(int *)&(x) >> 8) & 0xff)
/* runs an argument twice */
#define MACRO_MAX(a, b) ((a) > (b) ? (a) : (b))
/* depends on the type of its argument, as isnan does */
#define MACRO_KIND(x) _Generic((x), int: "int", double: "double", float: "float")
#define MACRO_SEVEN() 7
#define MACRO_SAY(text) do { printf("say %s\n", (text)); } while (0)
#define MACRO_FULL(x) ((x) == 255)
#define MACRO_LENGTH(text) ((int)strlen(*(text)))

/* a name that is a function and a macro */
static int macro_and_function(int x) { return x; }
#define macro_and_function(x) (macro_and_function((x) + 100))

/* a macro that names a function, and one that names a pointer to one */
static int macro_double(int x) { return 2 * x; }
static int (*macro_loaded)(int) = macro_double;
#define MACRO_ALIAS macro_double
#define MACRO_LOADED (*macro_loaded)

/* one macro for two structs, which are passed by value */
typedef struct { int size; int *items; } MacroInts;
typedef struct { int size; char *items; char padding[40]; } MacroBytes;
/* owns its argument, like any function that gets a carp value */
#define MACRO_TAKE_SIZE(v) (CARP_FREE((v).items), (v).size)
#define MACRO_FREE(v) CARP_FREE((v).items)
static MacroInts macro_ints(int size) {
  MacroInts v = {size, CARP_MALLOC(size * sizeof(int))};
  return v;
}
static MacroBytes macro_bytes(int size) {
  MacroBytes v = {size, CARP_MALLOC(size), {0}};
  return v;
}
static MacroInts macro_copy_ints(MacroInts *v) { return macro_ints(v->size); }
static MacroBytes macro_copy_bytes(MacroBytes *v) { return macro_bytes(v->size); }
#define MACRO_COPY_OF(v) \
  _Generic((v), MacroInts *: macro_copy_ints, MacroBytes *: macro_copy_bytes)(v)
#endif
