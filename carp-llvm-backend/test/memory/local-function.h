#ifndef METACARP_TEST_LOCAL_FUNCTION_H
#define METACARP_TEST_LOCAL_FUNCTION_H
#include <stdarg.h>
#include <stdlib.h>

/* functions that have no symbol for the linker */
static int local_twice(int x) { return 2 * x; }
static inline int local_thrice(int x) { return 3 * x; }
/* has no external definition, and is inlined without optimization too */
inline __attribute__((always_inline)) int local_inline(int x) { return 4 * x; }
static int local_zero_arguments(void) { return 7; }
static double local_widen(double x) { return x / 2; }
static int local_sum(int count, ...) {
  va_list values;
  int sum = 0;
  va_start(values, count);
  while (count--) sum += va_arg(values, int);
  va_end(values);
  return sum;
}
/* registered without a c name */
static int Local_named(int x) { return x + 1; }

/* one has a symbol, but it is not the symbol of a function */
static int (*local_pointer)(int) = local_twice;
int (*shared_pointer)(int) = local_thrice;
/* has a symbol */
int local_not(int x) { return x; }

/* state that all calls share */
static int local_count;
static int local_next(void) { return ++local_count; }
static void local_reset(int count) { local_count = count; }

static int local_apply(int (*f)(int), int x) { return f(x); }
static int local_is_twice(int (*f)(int)) { return f == local_twice; }

/* a struct that is passed by value */
typedef struct { int low; int high; } LocalRange;
static LocalRange local_range(int low) {
  LocalRange range = {low, low + 10};
  return range;
}
static int local_high(LocalRange range) { return range.high; }

/* a handle, which c owns */
typedef struct LocalHandle { int value; } LocalHandle;
static LocalHandle *local_open(int value) {
  LocalHandle *handle = CARP_MALLOC(sizeof(LocalHandle));
  handle->value = value;
  return handle;
}
static LocalHandle *local_copy(LocalHandle **handle) {
  return local_open((*handle)->value + 1);
}
static void local_close(LocalHandle *handle) { CARP_FREE(handle); }
static int local_value(LocalHandle **handle) { return (*handle)->value; }
#endif
