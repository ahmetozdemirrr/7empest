/* Example with one good and one intentionally broken test. */

#include <zephyr/ztest.h>

static int add(int a, int b)
{
	return a + b;
}

ZTEST(failing, test_passes)
{
	zassert_equal(add(2, 2), 4);
}

ZTEST(failing, test_fails_on_purpose)
{
	zassert_equal(add(2, 2), 5, "2 + 2 is %d, expected 5", add(2, 2));
}

ZTEST_SUITE(failing, NULL, NULL, NULL, NULL, NULL);
