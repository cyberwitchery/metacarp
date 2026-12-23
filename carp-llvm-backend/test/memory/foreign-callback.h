#ifndef METACARP_TEST_FOREIGN_CALLBACK_H
#define METACARP_TEST_FOREIGN_CALLBACK_H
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
