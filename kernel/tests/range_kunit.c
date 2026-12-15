// SPDX-License-Identifier: GPL-2.0-only
/* Exercise either provider through the public C declarations. */
#include <kunit/test.h>
#include <linux/range.h>

static void expect_slot(struct kunit *test, struct range slot, u64 start, u64 end)
{
	KUNIT_EXPECT_EQ(test, slot.start, start);
	KUNIT_EXPECT_EQ(test, slot.end, end);
}

static void range_contract(struct kunit *test)
{
	struct range slots[3];
	int nr;

	/* Append into uninitialized storage, then bridge a full prefix. */
	nr = add_range(slots, 2, 0, 1, 3);
	KUNIT_ASSERT_EQ(test, nr, 1);
	nr = add_range(slots, 2, nr, 5, 7);
	KUNIT_ASSERT_EQ(test, nr, 2);
	KUNIT_EXPECT_EQ(test, add_range(slots, 2, nr, 8, 9), 2);
	expect_slot(test, slots[0], 1, 3);
	expect_slot(test, slots[1], 5, 7);
	nr = add_range_with_merge(slots, 2, nr, 3, 5);
	KUNIT_ASSERT_EQ(test, nr, 1);
	expect_slot(test, slots[0], 1, 7);
	expect_slot(test, slots[1], 0, 0);

	/* Splitting fills the first hole, even when it precedes the input. */
	slots[0] = DEFINE_RANGE(0, 0);
	slots[1] = DEFINE_RANGE(10, 30);
	slots[2] = DEFINE_RANGE(0, 0);
	subtract_range(slots, 3, 15, 20);
	expect_slot(test, slots[0], 20, 30);
	expect_slot(test, slots[1], 10, 15);
	expect_slot(test, slots[2], 0, 0);

	/* No spare: expect the diagnostic and a committed left fragment. */
	slots[0] = DEFINE_RANGE(10, 30);
	subtract_range(slots, 1, 15, 20);
	expect_slot(test, slots[0], 10, 15);

	slots[0] = DEFINE_RANGE(8, 9);
	slots[1] = DEFINE_RANGE(2, 4);
	slots[2] = DEFINE_RANGE(1, 2);
	sort_range(slots, 2);
	expect_slot(test, slots[0], 2, 4);
	expect_slot(test, slots[1], 8, 9);
	expect_slot(test, slots[2], 1, 2);

	/* Moving the last entry into the hole leaves an unsorted prefix. */
	slots[0] = DEFINE_RANGE(0, 0);
	slots[1] = DEFINE_RANGE(2, 4);
	slots[2] = DEFINE_RANGE(8, 9);
	KUNIT_EXPECT_EQ(test, clean_sort_range(slots, 3), 2);
	expect_slot(test, slots[0], 2, 4);
	expect_slot(test, slots[1], 8, 9);
	expect_slot(test, slots[2], 0, 0);
}

static struct kunit_case range_cases[] = {
	KUNIT_CASE(range_contract),
	{}
};

static struct kunit_suite range_suite = {
	.name = "rlir-range",
	.test_cases = range_cases,
};

kunit_test_suite(range_suite);
