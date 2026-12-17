Written by woynert.

# Study on symbol visibility.

## Introduction

My goal is to find a way to generate static c libraries (.a files) that only expose the minimum amount of symbols the user will need. That can be used to generate a single file executable without conflicts, and that can have private symbols just like shared libraries.

# Laboratory

## Difference between static symbol and manually setting it to LOCAL.

    // foo.c
    #include "stdio.h"
    static void hello(void) {
        printf("Hello from foo.\n");
    }
    void foo_hello(void) {
        hello();
    }

Given the code above, if we compile with `gcc -c ../foo.c -o foo.o` we get this result:

    $ readelf -sW ./foo.o

    Symbol table '.symtab' contains 7 entries:
       Num:    Value          Size Type    Bind   Vis      Ndx Name
         0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND
         1: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS foo.c
         2: 0000000000000000     0 SECTION LOCAL  DEFAULT    1 .text
         3: 0000000000000000     0 SECTION LOCAL  DEFAULT    5 .rodata
         4: 0000000000000000    22 FUNC    LOCAL  DEFAULT    1 hello      <-- Note here "LOCAL"
         5: 0000000000000000     0 NOTYPE  GLOBAL DEFAULT  UND puts
         6: 0000000000000016    12 FUNC    GLOBAL DEFAULT    1 foo_hello

If we remove the `static` keyword we get:

    $ readelf -sW ./foo.o

    Symbol table '.symtab' contains 7 entries:
       Num:    Value          Size Type    Bind   Vis      Ndx Name
         0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND
         1: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS foo.c
         2: 0000000000000000     0 SECTION LOCAL  DEFAULT    1 .text
         3: 0000000000000000     0 SECTION LOCAL  DEFAULT    5 .rodata
         4: 0000000000000000    22 FUNC    GLOBAL DEFAULT    1 hello     <-- Note here "GLOBAL"
         5: 0000000000000000     0 NOTYPE  GLOBAL DEFAULT  UND puts
         6: 0000000000000016    12 FUNC    GLOBAL DEFAULT    1 foo_hello

In this case, the function `hello` will be usable to other libraries.

However we can use `objcopy` to make this public function equivalent to the static one:

    $ objcopy --localize-symbol=hello ./foo.o
    $ readelf -sW ./foo.o

    Symbol table '.symtab' contains 7 entries:
       Num:    Value          Size Type    Bind   Vis      Ndx Name
         0: 0000000000000000     0 NOTYPE  LOCAL  DEFAULT  UND
         1: 0000000000000000     0 FILE    LOCAL  DEFAULT  ABS foo.c
         2: 0000000000000000     0 SECTION LOCAL  DEFAULT    1 .text
         3: 0000000000000000     0 SECTION LOCAL  DEFAULT    5 .rodata
         4: 0000000000000000    22 FUNC    LOCAL  DEFAULT    1 hello   <-- It went from GLOBAL to LOCAL.
         5: 0000000000000000     0 NOTYPE  GLOBAL DEFAULT  UND puts
         6: 0000000000000016    12 FUNC    GLOBAL DEFAULT    1 foo_hello

As far as I know, doing this is equivalent to marking the function as `static`. The output of the command `nm ./foo.o` it's the same for either method.

## Trying to link to a LOCAL symbol.

Now we'll make a program that tries to use the `hello` function, which should always fail to link if it is static (LOCAL).

    // main.c
    #include "lib.h"
    int main(void) {
        hello();
    }

Output if `hello` is static:

    $ gcc ../main.c -o main foo.o
    main.c:(.text+0x5): undefined reference to `hello'
    collect2: error: ld returned 1 exit status

Output if `hello` is not static:

    $ gcc ../main.c -o main foo.o
    $ ./main
    Hello from foo.

Output if `hello` is NOT static but we change it to LOCAL using objcopy:

    $ objcopy --localize-symbol=hello ./foo.o
    $ gcc ../main.c -o main foo.o
    main.c:(.text+0x5): undefined reference to `hello'
    collect2: error: ld returned 1 exit status


## Symbol conflicts at compile time and link time

We'll have two libraries with conflicting symbol names:

    // foo.c                            |   // bar.c
    #include "stdio.h"                  |   #include "stdio.h"
    void hello(void) {                  |   void hello(void) {
        printf("Hello from foo.\n");    |       printf("Hello from bar.\n")
    }                                   |   }
    void foo_hello(void) {              |   void bar_hello(void) {
        hello();                        |       hello();
    }                                   |   }

    // main.c
    #include "lib.h"
    int main(void) {
        foo_hello();
        bar_hello();
    }

First, we'll test with both hello function being NOT static:

    $ gcc -c ../foo.c -o foo.o
    $ gcc -c ../bar.c -o bar.o
    $ gcc ../main.c -o main foo.o bar.o
    ld: bar.o: in function `hello':
    bar.c:(.text+0x0): multiple definition of `hello'; foo.o:foo.c:(.text+0x0): first defined here
    collect2: error: ld returned 1 exit status

Now. Let's introduce a third library that consumes both foo and bar:

    // baz.c
    #include "lib.h"
    void baz_hello(void) {
        foo_hello();
        bar_hello();
    }

Trying to create a shared library will result in the same error:

    $ gcc -c ../baz.c -o bar.o
    $ gcc -shared -o libbaz.so foo.o bar.o baz.o
    bar.c:(.text+0x0): multiple definition of `hello'; foo.o:foo.c:(.text+0x0): first defined here
    collect2: error: ld returned 1 exit status

So, the conclusion for this section is: The duplicated symbol is reliably detected when trying to create a shared library or executable where two object files have conflict.

## Symbol conflicts at runtime.

At runtime the linker will prefer the first symbol it can find that satisfies the name and will ignore collisions.

Let's make shared libraries out of foo and bar:

    $ gcc -shared -o libfoo.so foo.o
    $ gcc -shared -o libbar.so bar.o

Then let's try use the conflicting function:

    // main.c
    #include "lib.h"
    int main(void) {
        hello();
    }

If foo is linked first, foo's hello function will be called.

    $ gcc ../main.c -o main -L. -lfoo -lbar
    $ LD_LIBRARY_PATH=. ./main
    Hello from foo.

If bar is linked first, bar's function will be used.

    $ gcc ../main.c -o main -L. -lbar -lfoo
    $ LD_LIBRARY_PATH=. ./main
    Hello from bar.

This seems very intuitive. But look what happens if we try calling the intended public functions like this:

    // main.c
    #include "lib.h"
    int main(void) {
        foo_hello();
        bar_hello();
    }

    $ gcc ../main.c -o main -L. -lfoo -lbar
    $ LD_LIBRARY_PATH=. ./main
    Hello from foo.
    Hello from foo.

Now this is very bad because we were expecting:

    Hello from foo.
    Hello from bar.

What happens is of course all calls to `hello` will go through foo's version of it.


## Trying to solve runtime symbol conflict by patching shared library with objcopy.

Let's try the same experiment as above but let's mark `hello` as static in both foo.c and bar.c:

    $ gcc -c ../foo.c -o foo.o
    $ gcc -c ../bar.c -o bar.o
    $ gcc -shared -o libfoo.so foo.o
    $ gcc -shared -o libbar.so bar.o
    $ gcc ../main.c -o main -L. -lfoo -lbar
    $ LD_LIBRARY_PATH=. ./main
    Hello from foo.
    Hello from bar.

Now each library calls it's own internal reference to hello.

    $ readelf -Ws libfoo.so
    ...
    10: 0000000000001109    22 FUNC    LOCAL  DEFAULT   12 hello   <-- Notice "LOCAL".
    ...

Let's go back and REMOVE the static keyword. Back to when we have this issue at runtime:

    $ LD_LIBRARY_PATH=. ./main
    Hello from foo.
    Hello from foo.

How can we fix this WITHOUT modifying any code? So no static keyword is used?
If we change the visibility of `libfoo.so`'s hello function to static this will happen:

    $ readelf -Ws ./libfoo.so | grep " hello"
     7: 0000000000001119    22 FUNC    GLOBAL DEFAULT   12 hello
    20: 0000000000001119    22 FUNC    GLOBAL DEFAULT   12 hello

    $ objcopy --localize-symbol=hello ./libfoo.so
    
    $ readelf -Ws ./libfoo.so | grep " hello"
     7: 0000000000001119    22 FUNC    GLOBAL DEFAULT   12 hello
    20: 0000000000001119    22 FUNC    LOCAL  DEFAULT   12 hello  <-- Only this one turned LOCAL.

Here we can see objcopy only affected one instance of the hello symbol. We have two symbols because we have two sections: '.dynsym' and '.symtab'. objcopy Only affected '.symtab'. If we try to link and run main.c:

    $ gcc ../main.c -o main -L. -lfoo -lbar
    $ LD_LIBRARY_PATH=. ./main
    Hello from foo.
    Hello from foo.

As you can see it still prefers foo over bar. This is because despite being marked as 'LOCAL' (static) it still has a record under '.dynsym' that is marked 'GLOBAL'. As it turns out objcopy can't really modify the '.dynsym' table, and other ways to modify that table (afaik) seem rather hacky and ugly.


## Trying to solve runtime symbol conflict by patching object file with objcopy.

Now let's try the same approach but instead of applyng objcopy to libfoo.so let's use objcopy directly to the object file foo.o:

    $ gcc -c ../foo.c -o foo.o
    $ objcopy --localize-symbol=hello ./foo.o
    $ readelf -Ws ./foo.o | grep " hello"
        4: 0000000000000000    22 FUNC    LOCAL  DEFAULT    1 hello
    $ gcc -shared -o libfoo.so foo.o
    $ readelf -Ws ./libfoo.so | grep " hello"
        10: 0000000000001109    22 FUNC    LOCAL  DEFAULT   12 hello

Link and run:

    $ gcc ../main.c -o main -L. -lfoo -lbar
    $ LD_LIBRARY_PATH=. ./main
    Hello from foo.
    Hello from bar.

As you can see now it works as expected because `hello` function is being treated as a static symbol, and it has no record under '.dynsym'.

## Why using static (LOCAL) symbols doesn't scale to prevent collisions.

Let's say our library is a little more complex and it's composed of two files: foo.c and foo2.c. So we compile like this:

    // foo.c
    #include "stdio.h"
    static void hello(void) {
        printf("Hello from foo.\n");
    }
    void foo_hello(void) {
        hello();
    }

    // foo2.c
    void hello(void);
    void foo_hello2(void) {
        hello();
    }

    // main.c
    void foo_hello(void);
    void foo_hello2(void);
    void main(void) {
        foo_hello();
        foo_hello2();
    }

If hello is static it will fail:

    $ gcc -c ../foo.c -o foo.o
    $ gcc -c ../foo2.c -o foo2.o
    $ gcc ../main.c -o main foo.o foo2.o
    ld: foo2.o: in function `foo_hello2':
    foo2.c:(.text+0x5): undefined reference to `hello'
    collect2: error: ld returned 1 exit status

If hello is NOT static: It'll compile however the hello symbol will leak to global scope.

    $ gcc -shared -o libfoo.so foo.o foo2.o
    $ readelf -Ws libfoo.so
    ... '.dynsym' ...
     6: 000000000000113b    12 FUNC    GLOBAL DEFAULT   12 foo_hello2
     7: 0000000000001119    22 FUNC    GLOBAL DEFAULT   12 hello         <-- Leaked.
     8: 000000000000112f    12 FUNC    GLOBAL DEFAULT   12 foo_hello
    ... '.symtab' ...
    23: 000000000000113b    12 FUNC    GLOBAL DEFAULT   12 foo_hello2
    24: 0000000000001119    22 FUNC    GLOBAL DEFAULT   12 hello
    25: 000000000000112f    12 FUNC    GLOBAL DEFAULT   12 foo_hello

The problem here is we can't have `hello` be global scope because it could cause symbol conflicts.
Also, we can't have `hello` be static because then it won't be seen by `foo2.c`.


## Hidding symbol from global escope by using __attribute__((visibility("hidden")))

Now with this method we'll be able to have `hello` be accesible from any .o file inside our .so library, and inaccesible from outside consumers.

    // foo.c
    ...
    __attribute__((visibility("hidden")))
    void hello(void) {
        printf("Hello from foo.\n");
    }
    ...

Let's create a .so and inspect:

    $ gcc -c ../foo2.c -o foo2.o
    $ gcc -c ../foo.c -o foo.o
    $ gcc -shared -o libfoo.so foo.o foo2.o
    $ gcc ../main.c -o main -L. -lfoo
    $ LD_LIBRARY_PATH=. ./main
    Hello from foo.
    Hello from foo.
    $ readelf -Ws ./libfoo.so | grep " hello"
    15: 0000000000001109    22 FUNC    LOCAL  DEFAULT   12 hello

This way the only record of hello is inside '.symtab' and it's LOCAL.

This actually solves all problems but only for SHARED libraries.


## STATIC libraries: Trying to provoke symbol conflict.

    // bar.c
    #include "stdio.h"
    static void hello(void) {
        printf("hello from bar.\n");
    }
    void bar_hello(void) {
        hello();
    }

    // baz.c
    #include "stdio.h"
    static void hello(void) {
        printf("hello from baz.\n");
    }
    void baz_hello(void) {
        hello();
    }

    // main.c
    void bar_hello(void);
    void baz_hello(void);
    int main(void) {
        bar_hello();
        baz_hello();
    }


Let's assume bar and baz are completely unrelated libraries. Both of them have a static symbol called hello. Let's create a static library.

    $ gcc -c ../bar.c -o bar.o
    $ gcc -c ../baz.c -o baz.o
    $ ar rcs lib.a bar.o baz.o

    $ readelf -Ws bar.o | grep " hello"
         4: 0000000000000000    22 FUNC    LOCAL  DEFAULT    1 hello
    $ readelf -Ws baz.o | grep " hello"
         4: 0000000000000000    22 FUNC    LOCAL  DEFAULT    1 hello
    $ readelf -Ws lib.a | grep " hello"
         4: 0000000000000000    22 FUNC    LOCAL  DEFAULT    1 hello
         4: 0000000000000000    22 FUNC    LOCAL  DEFAULT    1 hello

    $ gcc -o main ../main.c lib.a
    $ readelf -Ws main | grep " hello"
        13: 000000000000114e    22 FUNC    LOCAL  DEFAULT   13 hello
        15: 0000000000001170    22 FUNC    LOCAL  DEFAULT   13 hello
    $ ./main
    hello from bar.
    hello from baz.

As you can see from the shell commands: even though the symbol `hello` exists twice the app manages to call the correct one every time.

## CONTINUE: Trying to provoke symbol conflict on STATIC libraries.

Let's say bar now has two files: bar.c and bar2.c.
And say baz now has two files: baz.c and baz2.c.

    // bar2.c
    void hello(void);
    void bar_hello2(void) {
        hello();
    }

    // baz2.c
    void hello(void);
    void baz_hello2(void) {
        hello();
    }

    // main.c
    void bar_hello(void);
    void bar_hello2(void);
    void baz_hello(void);
    void baz_hello2(void);
    int main(void) {
        bar_hello();
        bar_hello2();
        baz_hello();
        baz_hello2();
    }

The static keyword won't work this time because bar2.c won't see bar.c hello. Same case with baz2.
Using non static public hello will cause a conflict:

    $ gcc -c ../bar.c -o bar.o
    $ gcc -c ../bar2.c -o bar2.o
    $ gcc -c ../baz.c -o baz.o
    $ gcc -c ../baz2.c -o baz2.o
    $ ar rcs lib.a bar.o bar2.o baz.o baz2.o
    $ gcc -o main ../main.c lib.a
    ld: lib.a(baz.o): in function `hello':
    baz.c:(.text+0x0): multiple definition of `hello'; lib.a(bar.o):bar.c:(.text+0x0): first defined here
    collect2: error: ld returned 1 exit status

Using `__attribute__((visibility("hidden")))` yields the same error.

Let's try something different. Let's create two static libraries instead of one:

    $ ar rcs bar.a bar.o bar2.o
    $ ar rcs baz.a baz.o baz2.o
    $ gcc -o main ../main.c bar.a baz.a
    ld: baz.a(baz.o): in function `hello':
    baz.c:(.text+0x0): multiple definition of `hello'; bar.a(bar.o):bar.c:(.text+0x0): first defined here
    collect2: error: ld returned 1 exit status

As you can see that won't help either. So far we're running out of options:
1. Public function: Won't compile because of conflict.
2. Static function: Symbol won't be seen by other c files that need it.
3. Visibility hidden: Conflict, doesn't have an effect on static libraries.

## An actual solution for static libraries.

As far as my research goes, the most practical solution will be to namespace our libraries. Certainly we don't wanna mantain forks of libraries just to namespace them. Generally speaking C libraries should namespace all global symbols (even internals), but for libraries that don't do this there's another option which is to add the namespace AFTER compiling our objects. So let's try that.

We can rename a .obj symbol like this:

    // foo.c
    #include "stdio.h"
    void hello(void) {
        printf("Hello from foo.\n");
    }
    void foo_hello(void) {
        hello();
    }

    // redefine.txt
    hello foo___hello

Compile and patch:

    $ gcc -c ../foo.c -o foo.o
    $ readelf -Ws ./foo.o
         4: 0000000000000000    22 FUNC    GLOBAL DEFAULT    1 hello

    $ objcopy --redefine-syms=redefine.txt foo.o
    $ readelf -Ws ./foo.o
         4: 0000000000000000    22 FUNC    GLOBAL DEFAULT    1 foo___hello   <-- Renamed.

And now with a multi-file library (bar.c bar2.c and baz.c bar2.c):

    // bar.c                  // (same for baz.c)
    #include "stdio.h"
    static void hello(void) {
        printf("hello from bar.\n");
    }
    void bar_hello(void) {
        hello();
    }

    // bar2.c                 // (same for baz2.c)
    void hello(void);
    void bar_hello2(void) {
        hello();
    }

    // redefine.txt
    hello bar___hello

    // main.c
    void bar_hello(void);
    void bar_hello2(void);
    void baz_hello(void);
    void baz_hello2(void);
    int main(void) {
        bar_hello();
        bar_hello2();
        baz_hello();
        baz_hello2();
    }

Compile and patch:

    $ gcc -c ../bar.c -o bar.o
    $ gcc -c ../bar2.c -o bar2.o
    $ gcc -c ../baz.c -o baz.o
    $ gcc -c ../baz2.c -o baz2.o

    $ objcopy --redefine-syms=redefine.txt bar.o
    $ objcopy --redefine-syms=redefine.txt bar2.o

    $ gcc -o main ../main.c bar.o bar2.o baz.o baz2.o
    $ ./main
    hello from bar.
    hello from bar.
    hello from baz.
    hello from baz.

And like that we can finally have these two libraries coexisting on a singular executable. No shared libraries required. Now some observations:

The biggest PAIN will be to write the redefine.txt file. This file contains all symbols that need renaming. Ideally you would rename EVERYTHING and just leave intact your public facing API. The problem is, how to know WHICH symbols are public facing API and WHICH are not? Certainly you could maintain a list, but I dislike that idea.

## Does objcopy redefine causes any trouble when debugging with gdb?

    $ gcc -g -c ../bar.c -o bar.o
    $ gcc -g -c ../bar2.c -o bar2.o
    $ gcc -g -c ../baz.c -o baz.o
    $ gcc -g -c ../baz2.c -o baz2.o

    $ objcopy --redefine-syms=redefine.txt bar.o
    $ objcopy --redefine-syms=redefine.txt bar2.o

    $ gcc -g -o main ../main.c bar.o bar2.o baz.o baz2.o
    $ gdb ./main

After my testing so far I have had no issues with debugging. The debugger knew what hello function was being called without issue.

    $ gdb ./main
    Reading symbols from ./main...
    (gdb) break main
    Breakpoint 1 at 0x113d: file ../main.c, line 9.
    (gdb) r
    Breakpoint 1, main () at ../main.c:9
    9               bar_hello();
    (gdb) s
    bar_hello () at ../bar.c:6
    6               hello();
    (gdb)
    hello () at ../bar.c:3
    3               printf("hello from bar.\n");

## Automatic prefixing of symbols in .o/.a files.

I've written a script you can [find here](https://gist.github.com/Woynert/47c1bcfb879aa65531f8dd8b2553bdbe).

It will receive one or more header files, one or more .o/.a files, and a prefix. It will use a compiler to extract function definitions from the headers, these functions will be considered public and won't be renamed.

    $ cat ../bar.h
    #include "stdio.h"
    void bar_hello(void);
    void bar_hello2(void);

    $ readelf -Ws ./bar.a
         4: 0000000000000000    22 FUNC    GLOBAL DEFAULT    1 hello
         6: 0000000000000016    12 FUNC    GLOBAL DEFAULT    1 bar_hello
         3: 0000000000000000    12 FUNC    GLOBAL DEFAULT    1 bar_hello2

    $ prefix_static_lib.py -H ../bar.h -O bar.a  -prefix bar@__

    $ readelf -Ws ./bar.a

         4: 0000000000000000    22 FUNC    GLOBAL DEFAULT    1 bar@__hello
         6: 0000000000000016    12 FUNC    GLOBAL DEFAULT    1 bar_hello
         3: 0000000000000000    12 FUNC    GLOBAL DEFAULT    1 bar_hello2

As you can see from the output, it only renamed the private function `hello` to `bar@__hello`. Because `bar_hello` and `bar_hello2` were found in the header these were considered user facing functions so were left untouched.

