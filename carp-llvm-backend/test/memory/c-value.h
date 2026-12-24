#ifndef METACARP_TEST_C_VALUE_H
#define METACARP_TEST_C_VALUE_H

#define VALUE_LIMIT 300
/* does not fit an int */
#define VALUE_WIDE 70000000000L
typedef struct { int x; double y; } ValuePoint;
static ValuePoint value_point = {3, 4.5};
static char *value_text = "a value of c";
static int value_number = 12;

#endif
