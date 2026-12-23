#ifndef METACARP_TEST_FOREIGN_CALLBACK_H
#define METACARP_TEST_FOREIGN_CALLBACK_H
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>

typedef struct {
  uint64_t first;
  uint8_t middle;
  double last;
} CallbackWide;

typedef struct {
  int x;
  int y;
} CallbackSmall;

int callback_apply(int (*f)(int), int x) { return f(x); }
int callback_both(int (*f)(int), bool (*test)(int), int x) {
  return test(x) ? f(x) : -1;
}
double callback_mixed(double (*f)(int, double, float, int64_t), int x) {
  return f(x, 1.5, 2.5f, INT64_C(1) << 40);
}

/* macros that take a function */
#define CALLBACK_ALIAS callback_apply
#define CALLBACK_TWICE(f, x) callback_apply((f), callback_apply((f), (x)))

/* variadic functions, with a callback before and in the variable arguments */
int callback_sum(int (*f)(int), int count, ...) {
  va_list values;
  int sum = 0;
  va_start(values, count);
  for (int i = 0; i < count; i++) sum += f(va_arg(values, int));
  va_end(values);
  return sum;
}
int callback_last(int x, ...) {
  va_list values;
  int (*f)(int);
  va_start(values, x);
  f = va_arg(values, int (*)(int));
  va_end(values);
  return f(x);
}

/* a callback that C calls after the call that passed it has returned */
static int (*callback_kept)(int);
void callback_keep(int (*f)(int)) { callback_kept = f; }
int callback_run_kept(int x) { return callback_kept(x); }

/* a callback with an environment, which its owner has to free */
static int (*callback_kept_with)(void*, int);
static void* callback_env;
void callback_keep_with(int (*f)(void*, int), void* env) {
  callback_kept_with = f;
  callback_env = env;
}
int callback_run_kept_with(int x) {
  return callback_kept_with(callback_env, x);
}
void* callback_take_env(void) { return callback_env; }

int callback_measure(int (*f)(char*), char* text) { return f(text); }
char* callback_text(char* (*f)(int), int x) { return f(x); }

CallbackWide callback_wide(void) {
  CallbackWide value = {0};
  value.first = 11;
  value.middle = 7;
  value.last = 2.5;
  return value;
}
int callback_wide_check(CallbackWide value) {
  return value.first == 11 && value.middle == 7 && value.last == 2.5;
}
int callback_wide_in(int (*f)(CallbackWide)) { return f(callback_wide()); }
CallbackWide callback_wide_out(CallbackWide (*f)(int), int x) { return f(x); }
CallbackSmall callback_small(CallbackSmall (*f)(CallbackSmall, int), int x) {
  CallbackSmall value = {x, x + 1};
  return f(value, 3);
}
#endif
